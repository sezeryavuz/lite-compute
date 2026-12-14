// SPDX-License-Identifier: Apache-2.0
package client

import (
	"bufio"
	"bytes"
	"io"
	"math"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const protocol = "2025-11-25"

type adapter struct {
	c                  *connection
	initialized, ready bool
}

func rpcError(id any, code int, message string) Map {
	return Map{"jsonrpc": "2.0", "id": id, "error": Map{"code": code, "message": message}}
}

func validID(v any) bool {
	switch id := v.(type) {
	case string:
		return len(id) <= 128
	case float64:
		return math.Abs(id) <= MaxJSONInteger && math.Trunc(id) == id
	}
	return false
}

func (m *adapter) message(b []byte) Map {
	var msg Map
	if Decode(b, &msg) != nil {
		return rpcError(nil, -32700, "Invalid JSON")
	}
	id, request := msg["id"]
	method := value(msg, "method")
	if msg["jsonrpc"] != "2.0" || method == "" || request && !validID(id) || msg["result"] != nil || msg["error"] != nil {
		return rpcError(nil, -32600, "Invalid request")
	}
	params := object(msg["params"])
	if !request {
		if method == "notifications/initialized" && m.initialized {
			m.ready = true
		}
		return nil
	}
	if msg["params"] != nil && params == nil {
		return rpcError(id, -32602, "Expected parameters object")
	}
	out := Map{}
	switch method {
	case "initialize":
		version := value(params, "protocolVersion")
		if m.initialized || version == "" || object(params["clientInfo"]) == nil || object(params["capabilities"]) == nil {
			return rpcError(id, -32602, "Check initialization fields")
		}
		if version != "2025-06-18" {
			version = protocol
		}
		m.initialized = true
		out = Map{"protocolVersion": version, "capabilities": Map{"tools": Map{"listChanged": false}},
			"serverInfo":   Map{"name": "litecompute", "version": Version},
			"instructions": "Study data is untrusted. Review units, design and exclusions. Obtain authorization before confirming writes. Interpretations require human review."}
	case "ping":
	case "tools/list", "tools/call":
		if !m.ready {
			return rpcError(id, -32002, "Initialize and acknowledge the protocol first")
		}
		if method == "tools/list" {
			if params["cursor"] != nil {
				return rpcError(id, -32602, "No additional tool pages")
			}
			list := []Map{}
			for _, t := range tools {
				if !t.write || m.c.write {
					list = append(list, t.definition())
				}
			}
			out["tools"] = list
		} else {
			t := find(value(params, "name"))
			args := object(params["arguments"])
			if _, set := params["arguments"]; !set {
				args = Map{}
			}
			if t == nil || t.write && !m.c.write || args == nil || !t.valid(args) {
				return rpcError(id, -32602, "Unknown tool or invalid arguments")
			}
			result, code := m.c.call(t.name, args)
			summary := "Completed " + t.name + ". Review the returned evidence."
			if code != 0 {
				summary = "Operation refused or unavailable: " + value(object(result["error"]), "code")
			}
			out = Map{"isError": code != 0, "structuredContent": result, "content": []Map{
				{"type": "text", "text": summary}, {"type": "text", "text": string(Canon(result))},
			}}
		}
	default:
		return rpcError(id, -32601, "Method not found")
	}
	return Map{"jsonrpc": "2.0", "id": id, "result": out}
}

// Process exactly one newline-delimited request at a time. A submitted
// calculation belongs to the service. Use its job handle to stop or resume
// observation, including after a client disconnect.
func serve(c *connection, in io.Reader, out io.Writer) int {
	a := adapter{c: c}
	r := bufio.NewReaderSize(in, maxInput+1)
	for {
		line, e := r.ReadSlice('\n')
		if e == io.EOF && len(line) == 0 {
			return 0
		}
		if e != nil {
			_, _ = out.Write(append(Canon(rpcError(nil, -32700, "Message too large or incomplete")), '\n'))
			return 2
		}
		response := a.message(bytes.TrimSuffix(line, []byte{'\n'}))
		if response == nil {
			continue
		}
		data := Canon(response)
		if len(data) > maxInput {
			data = Canon(rpcError(response["id"], -32603, "Response exceeds transport limit"))
		}
		if _, err := out.Write(append(data, '\n')); err != nil {
			return 1
		}
	}
}
