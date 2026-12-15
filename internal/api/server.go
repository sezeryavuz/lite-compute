// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	json "encoding/json/v2"
	"errors"
	"io"
	"mime"
	"net"
	"net/http"
	"regexp"
	"strconv"
	"strings"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/provider"
	"github.com/sezeryavuz/lite-compute/internal/runner"
	"github.com/sezeryavuz/lite-compute/web"
)

type Service struct {
	activity     activityLog
	disabled     []string
	providers    *provider.Manager
	ticketKey    string
	store        *catalog.Store
	engine       runner.Engine
	auth         *Access
	host, origin string
	mux          *http.ServeMux
	env          Map
	queue        *queue
	dedup        operationLocks
	requests     requestBudget
	ctx          context.Context
	stop         context.CancelFunc
}
type call struct {
	w         http.ResponseWriter
	r         *http.Request
	p         Principal
	body      []byte
	operation string
}

// An explicit null must never turn an expiry into an unlimited grant.
// Apply this rule to incoming declarations, including nested replay sources,
// without changing the decoder for already persisted catalogue documents.
var requestFields = json.WithUnmarshalers(json.UnmarshalFunc(func(b []byte, r *catalog.Rights) error {
	if !DecodeOptions(b, r, 1) {
		return errors.New("invalid permission fields")
	}
	return nil
}))

func (c *call) decode(v any) bool {
	return len(c.body) > 0 && !bytes.Equal(bytes.TrimSpace(c.body), []byte("null")) && Decode(c.body, v, requestFields) == nil
}
func (c *call) id() string          { return c.r.PathValue("id") }
func (c *call) match(v string) bool { return c.r.Header.Get("If-Match") == strconv.Quote(v) }
func (c *call) tag(v string)        { c.w.Header().Set("ETag", strconv.Quote(v)) }
func (c *call) page() (int, int, bool) {
	q := c.r.URL.Query()
	offset, limit := 0, 50
	var err error
	if q.Has("offset") {
		offset, err = strconv.Atoi(q.Get("offset"))
		if err != nil || len(q["offset"]) != 1 {
			return 0, 0, false
		}
	}
	if q.Has("limit") {
		limit, err = strconv.Atoi(q.Get("limit"))
		if err != nil || len(q["limit"]) != 1 {
			return 0, 0, false
		}
	}
	return offset, limit, offset >= 0 && limit > 0 && limit <= 200
}

type answer struct {
	status int
	body   any
}

func ok(v any) answer                        { return answer{200, v} }
func created(v any) answer                   { return answer{201, v} }
func fail(status int, code, m string) answer { return answer{status, Map{"error": Fail(code, m)}} }
func denied() answer {
	return fail(403, "FORBIDDEN", "The current grant or source rights do not allow this action.")
}
func hidden() answer { return fail(404, "NOT_FOUND", "This resource is unavailable.") }
func invalid() answer {
	return fail(422, "INVALID_REQUEST", "Check required fields, identifiers and supported options.")
}
func stale() answer {
	return fail(412, "STALE_PREVIEW", "Review the current revision before confirming.")
}
func storage() answer {
	return fail(503, "STORAGE", "Storage unavailable. Check capacity and integrity.")
}
func busy() answer {
	return fail(429, "CAPACITY", "Wait for active work to finish or cancel an attempt.")
}
func problem(err error) answer {
	if errors.Is(err, catalog.ErrInvisible) {
		return hidden()
	}
	if errors.Is(err, catalog.ErrConflict) {
		return stale()
	}
	var f *Fault
	if errors.As(err, &f) {
		status := 422
		switch f.Code {
		case "SOURCE_SIZE", "FIELD_SIZE":
			status = 413
		case "SAVED_LIMIT", "DISK_RESERVE", "RESOURCE_LIMIT":
			status = 429
		case "WORKER_UNAVAILABLE", "WORKER_FAILED", "INVALID_WORKER_RESULT", "INVALID_TABLE", "INVALID_RESULT", "SOURCE_UNAVAILABLE":
			status = 503
		}
		return answer{status, Map{"error": f}}
	}
	return storage()
}
func limited(r io.Reader, n int64) ([]byte, error) {
	b, e := io.ReadAll(io.LimitReader(r, n+1))
	if int64(len(b)) > n {
		return nil, Fail("SOURCE_SIZE", "Reduce the request size.")
	}
	return b, e
}
func send(w http.ResponseWriter, a answer) {
	if observation, ok := w.(*workResponse); ok {
		observation.result(a)
	}
	if a.status == 0 {
		return
	}
	if a.status == 429 && w.Header().Get("Retry-After") == "" {
		w.Header().Set("Retry-After", "2")
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(a.status)
	_, _ = w.Write(Canon(a.body))
}
func New(st *catalog.Store, engine runner.Engine, auth *Access, host string, env Map, live, sim bool, disabled []string, ceiling provider.Allowance) (*Service, error) {
	ctx, stop := context.WithCancel(context.Background())
	s := &Service{requests: newBudget(st.Limits.Slots), disabled: disabled, ticketKey: ID(), store: st, engine: engine, auth: auth, host: host, mux: http.NewServeMux(), env: env, ctx: ctx, stop: stop}
	s.origin = "http://" + host
	if auth.hosted {
		s.origin = "https://" + host
	}
	s.mux.HandleFunc("POST /api/v1/session", s.login)
	s.route("GET /session", "", func(c *call) answer {
		reply := Map{"csrf": c.p.CSRF, "owner": c.p.Owner, "expires": c.p.Expires, "profile": s.store.Limits.Profile}
		if c.p.Owner {
			components := []string{"core"}
			if s.engine.Columnar() {
				components = append(components, "columnar")
			}
			if s.engine.Statistics() {
				components = append(components, "statistics")
			}
			methods := []string{}
			for _, d := range catalogue {
				if s.available(d.key) == "" {
					methods = append(methods, implementation(d.key))
				}
			}
			reply["components"], reply["methods"] = components, methods
		} else {
			s.clientSession(c.p, reply)
		}
		return ok(reply)
	})
	s.route("DELETE /session", "", func(c *call) answer {
		s.providers.Disconnect(c.p.ID)
		s.auth.revoke(c.p.ID)
		s.queue.recheck()
		return ok(Map{"signedOut": true})
	})
	s.storageRoutes()
	s.route("GET /clients", "owner", s.clients)
	s.route("POST /clients", "owner", s.clients)
	s.route("DELETE /clients/{id}", "owner", s.clients)
	s.route("GET /datasets", "catalog:read", s.datasets)
	s.route("POST /datasets", "dataset:create", s.datasets)
	s.route("GET /datasets/{id}/versions", "data:read", s.versions)
	s.route("GET /datasets/{id}/drafts", "data:read", s.draftPage)
	s.route("POST /datasets/{id}/drafts", "data:write", s.upload)
	s.route("GET /drafts/{id}", "data:read", s.draft)
	s.route("POST /drafts/{id}/inspect", "data:write", s.draftInspection)
	s.route("PUT /drafts/{id}/schema", "data:write", s.draft)
	s.route("POST /drafts/{id}/validation/cancel", "data:write", s.cancelValidation)
	s.route("POST /datasets/{id}/versions", "data:write", s.versions)
	s.route("GET /versions/{id}", "data:read", s.version)
	s.route("GET /versions/{id}/records", "data:read", s.records)
	s.route("GET /versions/{id}/changes", "data:read", s.changes)
	s.route("POST /versions/{id}/preview", "data:read", s.analysis)
	s.route("POST /versions/{id}/jobs", "run:create", s.analysis)
	s.route("GET /jobs/{id}", "run:read", s.job)
	s.route("POST /jobs/{id}/cancel", "run:cancel", s.job)
	s.route("GET /runs", "run:read", s.history)
	s.route("GET /jobs", "run:read", s.history)
	s.route("GET /runs/{id}", "run:read", s.run)
	s.route("POST /runs/{id}/replays/preview", "run:create", s.localReplay)
	s.route("POST /runs/{id}/replays", "run:create", s.localReplay)
	s.route("GET /runs/{id}/compare", "run:read", s.compare)
	s.route("GET /runs/{id}/diagnostics", "data:read", s.details)
	s.route("GET /runs/{id}/diagnostics/overview", "data:read", s.diagnosticOverview)
	s.route("GET /runs/{id}/diagnostics/changes", "run:read", s.evaluationChanges)
	s.route("GET /runs/{id}/membership", "data:read", s.members)
	s.route("POST /versions/{id}/transforms/preview", "data:write", s.transform)
	s.route("POST /versions/{id}/transforms", "data:write", s.transform)
	s.route("GET /openapi.json", "methods:read", s.contract)
	s.route("GET /methods", "methods:read", s.methods)
	s.route("GET /methods/{id}", "methods:read", s.methods)
	s.route("POST /datasets/{id}/revoke", "owner", s.revoke)
	s.exportRoutes()
	pm, err := provider.New(st, live, sim, ceiling)
	if err != nil {
		stop()
		return nil, err
	}
	s.providers = pm
	s.providerRoutes()
	s.queue = newQueue(s)
	if e := s.recoverJobs(); e != nil {
		s.Close()
		return nil, e
	}
	if e := s.recoverValidations(); e != nil {
		s.Close()
		return nil, e
	}
	s.queue.wait.Go(s.expiry)
	return s, nil
}
func (s *Service) Stop()  { s.stop() }
func (s *Service) Close() { s.Stop(); s.providers.Close(); s.queue.wait.Wait() }
func (s *Service) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	defer func() {
		if recover() != nil {
			send(w, storage())
		}
	}()
	h := w.Header()
	h.Set("X-Content-Type-Options", "nosniff")
	h.Set("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
	h.Set("Referrer-Policy", "no-referrer")
	h.Set("Cache-Control", "no-store")
	if r.Host != s.host && !(s.auth.hosted && r.URL.Path == "/readyz" && r.Host == "healthcheck.railway.app") {
		w.WriteHeader(403)
		return
	}
	if s.auth.hosted && r.URL.Path != "/healthz" && r.URL.Path != "/readyz" {
		peer, _, e := net.SplitHostPort(r.RemoteAddr)
		allowed := e == nil && peer == s.auth.Gateway && len(r.Header.Values("X-Forwarded-Proto")) == 1 && r.Header.Get("X-Forwarded-Proto") == "https"
		if s.auth.MutualTLS {
			allowed = r.TLS != nil && len(r.TLS.VerifiedChains) > 0 && len(r.Header.Values("X-Forwarded-Proto")) == 0 && len(r.Header.Values("Forwarded")) == 0
		}
		if !allowed {
			w.WriteHeader(403)
			return
		}
		h.Set("Strict-Transport-Security", "max-age=31536000")
	}
	if values := r.Header.Values("Origin"); len(values) > 1 || len(values) == 1 && values[0] != s.origin {
		w.WriteHeader(403)
		return
	}
	switch r.URL.Path {
	case "/healthz":
		send(w, ok(Map{"status": "alive"}))
		return
	case "/readyz":
		if !s.store.Healthy() {
			send(w, answer{503, Map{"status": "unavailable"}})
		} else {
			send(w, ok(Map{"status": "ready"}))
		}
		return
	case "/", "/app.css", "/app.js", "/studies.js", "/library.js", "/jobs.js", "/explain.js", "/summaries.js", "/counts.js", "/count_changes.js", "/contrast_changes.js", "/evaluation_changes.js", "/digest.js", "/import.js", "/analysis.js", "/results.js", "/prepare.js", "/observations.js", "/overview.js", "/replay.js", "/providers.js", "/owner.js", "/examples/motion.csv", "/examples/assay.csv":
		name := strings.TrimPrefix(r.URL.Path, "/")
		if name == "" {
			name = "index.html"
		}
		b, e := web.Files.ReadFile(name)
		if e != nil {
			w.WriteHeader(404)
			return
		}
		kind := map[string]string{"index.html": "text/html", "app.js": "text/javascript", "studies.js": "text/javascript", "library.js": "text/javascript", "jobs.js": "text/javascript", "explain.js": "text/javascript", "summaries.js": "text/javascript", "counts.js": "text/javascript", "count_changes.js": "text/javascript", "contrast_changes.js": "text/javascript", "evaluation_changes.js": "text/javascript", "digest.js": "text/javascript", "import.js": "text/javascript", "analysis.js": "text/javascript", "results.js": "text/javascript", "prepare.js": "text/javascript", "observations.js": "text/javascript", "overview.js": "text/javascript", "replay.js": "text/javascript", "providers.js": "text/javascript", "owner.js": "text/javascript", "app.css": "text/css"}[name]
		if kind == "" {
			kind = "text/plain"
		}
		h.Set("Content-Type", kind+"; charset=utf-8")
		w.Write(b)
		return
	}
	s.mux.ServeHTTP(w, r)
}

var validKey = regexp.MustCompile("^[A-Za-z0-9_-]{16,100}$")

func (s *Service) route(pattern, grant string, fn func(*call) answer) {
	method, path, _ := strings.Cut(pattern, " ")
	s.mux.HandleFunc(method+" /api/v1"+path, func(w http.ResponseWriter, r *http.Request) {
		p, yes := s.auth.authorize(r)
		if !yes {
			send(w, fail(401, "AUTHENTICATION", "Pair a session or supply a valid scoped credential."))
			return
		}
		if kind := workClass(method, path); kind != noActivity {
			begin := time.Now()
			observed := &workResponse{w, classify("INTERRUPTED")}
			defer func() { s.observe(kind, observed.reason, begin) }()
			w = observed
		}
		if s.store.SpaceUnsafe() && path != "/storage" && path != "/session" {
			send(w, storage())
			return
		}
		if grant != "" && !p.has(grant) {
			send(w, denied())
			return
		}
		if !s.auth.debit(p, path, false, 0) {
			send(w, spent())
			return
		}
		delegated := !p.Owner && strings.HasPrefix(grant, "provider:")
		if delegated && !s.providers.Linked(p.ProviderEpoch) {
			send(w, denied())
			return
		}
		credential := strings.Contains(path, "/credentials")
		if credential && (!s.providers.AcceptsCredential() || Now()-p.Recent > 300) {
			// Reject before reading the body or acknowledging Expect: 100-continue.
			w.Header().Set("Connection", "close")
			send(w, denied())
			return
		}
		c := &call{w: w, r: r, p: p}
		if method == "GET" && !(strings.Contains(path, "/providers/zenodo/records/") && r.Header.Get("X-Confirmation") != "") {
			release := s.requests.admit(w, method, path)
			if release == nil {
				return
			}
			defer release()
			send(w, fn(c))
			return
		}
		key := r.Header.Get("Idempotency-Key")
		if len(r.Header.Values("Idempotency-Key")) != 1 || !validKey.MatchString(key) {
			send(w, fail(422, "OPERATION_KEY", "Supply a unique Idempotency-Key of 16–100 characters."))
			return
		}
		scope := p.ID
		if p.Owner {
			scope = "owner"
		}
		k := Sum([]byte(scope + "\x00" + key))
		unlock, ok := s.dedup.take(r.Context(), k)
		if !ok {
			return
		}
		defer unlock()
		// A concurrent creation may have added the new dataset to this
		// principal while this request waited for its operation key.
		refreshed, valid := s.auth.authorize(r)
		if !valid || refreshed.ID != p.ID || delegated && !s.providers.Linked(refreshed.ProviderEpoch) {
			send(w, denied())
			return
		}
		c.p = refreshed
		// Duplicate waiters take turns before competing for an HTTP slot.
		// In particular, a retry burst cannot starve unrelated requests.
		release := s.requests.admit(w, method, path)
		if release == nil {
			return
		}
		defer release()
		isFile := strings.HasSuffix(path, "/drafts")
		var fp, submission string
		if isFile {
			fp = r.Header.Get("X-Content-SHA256")
			if len(fp) != 64 || len(r.Header.Values("X-Content-SHA256")) != 1 || len(r.Header.Values("X-Parent-Version")) > 1 {
				send(w, invalid())
				return
			}
		} else {
			limit := int64(MiB)
			if credential {
				limit = 4096
				if method != "DELETE" && (len(r.Header.Values("Submission-Id")) != 1 || !validKey.MatchString(r.Header.Get("Submission-Id"))) {
					send(w, invalid())
					return
				}
			}
			if r.ContentLength != 0 {
				media, options, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
				charset := options["charset"]
				if err != nil || media != "application/json" || len(r.Header.Values("Content-Type")) != 1 || (charset != "" && !strings.EqualFold(charset, "utf-8")) {
					send(w, invalid())
					return
				}
			}
			b, e := limited(r.Body, limit)
			if e != nil {
				send(w, problem(e))
				return
			}
			c.body = bytes.TrimSpace(b)
			if credential {
				defer clear(b)
				fp = r.Header.Get("Submission-Id")
				if method != "DELETE" {
					submission = fp
				}
			} else {
				fp = Sum(c.body)
			}
		}
		// A cleanup inspection must leave even the retry ledger untouched.
		// This read-only POST accepts an operation key but always recomputes.
		if path == "/storage/cleanup/preview" {
			send(w, fn(c))
			return
		}
		intent := Digest([]string{method, r.URL.Path, fp, r.Header.Get("If-Match"), r.Header.Get("X-Search-ID"), r.Header.Get("X-Confirmation")})
		if isFile && r.Header.Get("X-Parent-Version") != "" {
			intent = Digest([]string{intent, r.Header.Get("X-Parent-Version")})
		}
		if path == "/drafts/{id}/schema" && len(r.Header.Values("Prefer")) > 1 {
			send(w, invalid())
			return
		}
		if path == "/drafts/{id}/schema" && r.Header.Get("Prefer") != "" {
			intent = Digest([]string{intent, r.Header.Get("Prefer")})
		}
		var old, target string
		var status int
		db := s.store.DB
		err := db.QueryRow("SELECT intent,status,target FROM operations WHERE key=? AND expires>?", k, Now()).Scan(&old, &status, &target)
		if err == nil {
			if old != intent {
				send(w, fail(409, "CONFLICT", "Use a new operation key after reviewing changes."))
				return
			}
			send(w, s.prior(c, status, target))
			return
		}
		if err != sql.ErrNoRows {
			send(w, storage())
			return
		}
		if !s.auth.debit(c.p, path, true, r.ContentLength) {
			send(w, spent())
			return
		}
		c.operation = k
		if e := s.beginOperation(c, path, intent, submission); e != nil {
			if errors.Is(e, catalog.ErrConflict) {
				send(w, fail(409, "SUBMISSION_USED", "Enter a new submission ID for a distinct change."))
			} else {
				send(w, problem(e))
			}
			return
		}
		a := fn(c)
		target = targetOf(a)
		if _, err = db.Exec("UPDATE operations SET status=?,target=? WHERE key=? AND status=0", a.status, target, k); err != nil {
			send(w, storage())
			return
		}
		send(w, a)
	})
}
func (s *Service) allowed(p Principal, id string) bool {
	ds, e := catalog.All(s.store.DB, id)
	if e != nil {
		return false
	}
	for _, d := range ds {
		if !p.sees(d.ID) || !p.permitted(d) {
			return false
		}
	}
	return true
}
func (s *Service) get(c *call, id, kind string, v any) bool {
	return catalog.Get(s.store.DB, id, kind, v) == nil && s.allowed(c.p, id)
}
func (s *Service) work(ctx context.Context, claim *catalog.Reservation, q Request, input, right string, receive func(Output, string) answer) answer {
	dir, e := claim.Scratch()
	if e != nil {
		return problem(e)
	}
	defer claim.Clear()
	q.Limits = s.store.Limits
	q.Limits.Scratch = claim.ScratchLimit()
	if q.Action == "records" {
		// A record page reads an existing immutable schema. Check that
		// exact width against the profile's supported maximum. New-table
		// restrictions apply to creation and computation only.
		width := len(q.Schema.Columns)
		if width < 1 || width > Profiles[q.Limits.Profile].Columns {
			return storage()
		}
		q.Limits.Columns = width
	}
	o := s.engine.Run(ctx, q, input, right, dir)
	if o.Error != nil {
		return problem(o.Error)
	}
	if ctx.Err() != nil {
		return hidden()
	}
	return receive(o, dir)
}

func (s *Service) ticket(c *call, value any) string {
	mac := hmac.New(sha256.New, []byte(s.ticketKey))
	mac.Write(Canon([]any{c.p.ID, value}))
	return hex.EncodeToString(mac.Sum(nil))
}

// The contract ships with the exact binary. Reading it never contacts a
// registry and never exposes installation or session data.
func (s *Service) contract(c *call) answer {
	data, err := web.Files.ReadFile("openapi.json")
	if err != nil {
		return storage()
	}
	c.w.Header().Set("Content-Type", "application/json")
	c.w.WriteHeader(http.StatusOK)
	_, _ = c.w.Write(data)
	return answer{}
}
