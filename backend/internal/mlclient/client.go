// Package mlclient talks to the internal Python ML service over HTTP.
//
// Keeping every call to another service in one small package means the rest of the
// backend never builds URLs or parses responses itself, and tests can swap it for a fake.
package mlclient

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

// Client calls the ML service. The zero value is not usable: create one with New.
type Client struct {
	baseURL string
	http    *http.Client // a pointer (*) to a shared, reusable HTTP client
}

// New returns a Client for the service at baseURL (e.g. "http://127.0.0.1:8001").
func New(baseURL string) *Client {
	return &Client{ // & takes the address, so we return a pointer to the new Client
		baseURL: strings.TrimRight(baseURL, "/"),
		// Always set a timeout: without one, a hung service would hang us too.
		http: &http.Client{Timeout: 3 * time.Second},
	}
}

// healthResponse mirrors the Health schema in api/http/ml.yaml.
// The `json:"..."` tags tell encoding/json which JSON key maps to which field.
type healthResponse struct {
	Status  string `json:"status"`
	Service string `json:"service"`
	Version string `json:"version"`
}

// Health returns nil when the ML service answers its health check, otherwise an error.
//
// (c *Client) makes this a *method* on Client. ctx carries the request's deadline and
// cancellation: if the caller gives up, the outgoing HTTP call is cancelled too.
func (c *Client) Health(ctx context.Context) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.baseURL+"/health", nil)
	if err != nil {
		return fmt.Errorf("build request: %w", err) // %w wraps the original error
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return fmt.Errorf("call ml service: %w", err)
	}
	// defer runs when the function returns, however it returns: the classic way to make
	// sure resources (here, the network connection) are released.
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("ml service returned HTTP %d", resp.StatusCode)
	}
	var body healthResponse
	if err := json.NewDecoder(resp.Body).Decode(&body); err != nil {
		return fmt.Errorf("decode ml health: %w", err)
	}
	if body.Status != "ok" {
		return fmt.Errorf("ml service status %q", body.Status)
	}
	return nil
}
