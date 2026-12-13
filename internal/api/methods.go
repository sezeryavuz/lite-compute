package api

import . "github.com/sezeryavuz/lite-compute/internal/model"

func (s *Service) methods(c *call) answer {
	var methods []Map
	for _, id := range []string{"summary@1.0.0", "ols1@1.0.0"} {
		m := Map{"id": id, "design": "descriptive", "precision": "millionths", "maxRows": 50000}
		if c.id() == id {
			return ok(m)
		}
		methods = append(methods, m)
	}
	if c.id() != "" {
		return hidden()
	}
	return ok(Map{"items": methods})
}
