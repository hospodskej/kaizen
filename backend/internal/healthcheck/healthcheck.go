// Package healthcheck lets the backend binary check on itself:
//
//	kaizen-backend healthcheck
//
// exits 0 when the server answers on its health endpoint and 1 when it doesn't.
//
// Why the binary does this itself: Docker decides whether a container is "healthy" by
// running a command inside it. The usual command is curl, but the backend image is
// distroless (no shell, no curl: less to attack), so the only program in it is ours.
package healthcheck

import (
	"context"
	"fmt"
	"net"
	"net/http"
)

// HealthPath is the endpoint probed. It answers 200 whenever the backend itself is up,
// even if the ML service is down ("degraded"), which is what a liveness check wants: a
// missing ML service is not a reason to restart the backend.
const HealthPath = "/api/v1/health"

// URLFor turns the address the server listens on (KAIZEN_ADDR, e.g. "0.0.0.0:8080")
// into the URL to probe from inside the same container.
//
// "0.0.0.0" (and "::", or an empty host) means "listen on every network interface"; it
// is not an address you can connect *to*, so the probe uses loopback instead.
func URLFor(listenAddr string) (string, error) {
	host, port, err := net.SplitHostPort(listenAddr)
	if err != nil {
		return "", fmt.Errorf("listen address %q is not host:port: %w", listenAddr, err)
	}
	switch host {
	case "", "0.0.0.0", "::":
		host = "127.0.0.1"
	}
	// JoinHostPort adds the [brackets] IPv6 addresses need, e.g. "[::1]:8080".
	return "http://" + net.JoinHostPort(host, port) + HealthPath, nil
}

// Probe sends one GET to url and reports an error unless the answer is 200 OK.
//
// It takes the *http.Client as a parameter instead of creating one, so tests (and the
// caller) decide the timeout. ctx lets the caller cancel or time out the request.
func Probe(ctx context.Context, client *http.Client, url string) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return err
	}
	resp, err := client.Do(req)
	if err != nil {
		return fmt.Errorf("health check: %w", err)
	}
	// defer runs when the function returns: the response body must always be closed,
	// or the connection leaks.
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("health check: %s answered %d", url, resp.StatusCode)
	}
	return nil
}
