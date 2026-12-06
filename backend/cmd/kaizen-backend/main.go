// Command kaizen-backend is the backend server's entry point.
//
// Every Go program starts in package main, function main(). By convention entry points
// live under cmd/<name>/ and stay tiny: read config, wire the pieces together, run.
package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/hospodskej/kaizen/backend/internal/calsync"
	"github.com/hospodskej/kaizen/backend/internal/config"
	"github.com/hospodskej/kaizen/backend/internal/google"
	"github.com/hospodskej/kaizen/backend/internal/healthcheck"
	"github.com/hospodskej/kaizen/backend/internal/httpapi"
	"github.com/hospodskej/kaizen/backend/internal/mlclient"
	"github.com/hospodskej/kaizen/backend/internal/planner"
	"github.com/hospodskej/kaizen/backend/internal/version"
)

func main() {
	// os.Args holds the command line: os.Args[0] is the program, the rest are arguments.
	// "kaizen-backend healthcheck" is how Docker asks whether the server is up (see
	// internal/healthcheck for why the binary checks itself).
	if len(os.Args) == 2 && os.Args[1] == "healthcheck" {
		if err := checkHealth(); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}

	// slog is Go's structured logger: key/value pairs instead of free text.
	logger := slog.New(slog.NewTextHandler(os.Stdout, nil))
	// Make it the default too, so packages that log through slog's top-level functions
	// (like httpapi's error logging) write to the same place in the same format.
	slog.SetDefault(logger)

	if err := run(logger); err != nil {
		logger.Error("backend stopped", "error", err)
		os.Exit(1)
	}
}

// run holds the real startup logic. Keeping main() tiny and returning errors from run()
// makes the flow easy to read and to test.
func run(logger *slog.Logger) error {
	cfg, err := config.Load()
	if err != nil {
		return err
	}

	// Load the planner's saved data. A corrupt file stops startup with a clear message
	// rather than being overwritten (see planner.Open).
	store, err := planner.Open(cfg.DataDir)
	if err != nil {
		return err
	}

	// Google Calendar: the connection (it loads a saved sign-in, if any) and the sync
	// service on top of the planner. Without a client id and secret it simply stays
	// "not set up" and the planner works locally.
	googleConn, err := google.NewConnection(google.Config{
		ClientID:     cfg.GoogleClientID,
		ClientSecret: cfg.GoogleClientSecret,
		RedirectURL:  cfg.GoogleRedirectURL,
	}, cfg.DataDir)
	if err != nil {
		return err
	}
	calendar := calsync.New(store, googleConn)

	handler := httpapi.NewHandler(httpapi.Deps{
		Version:  version.Version,
		ML:       mlclient.New(cfg.MLURL),
		WebDir:   cfg.WebDir,
		Planner:  store,
		Calendar: calendar,
		Google:   googleConn,
	})

	srv := &http.Server{
		Addr:    cfg.Addr,
		Handler: handler,
		// Timeouts protect against slow or stuck clients holding connections forever.
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
		// Request headers are small; 64 KB is plenty (Go's default is 1 MB). << is a bit
		// shift: 64 << 10 = 64 × 1024.
		MaxHeaderBytes: 64 << 10,
	}

	// ctx is cancelled when the process receives Ctrl+C (SIGINT) or SIGTERM (what Docker
	// sends on "docker stop"). That lets us shut down gracefully.
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	// Sync with Google Calendar every few minutes, in the background, until shutdown
	// cancels ctx. (It does nothing while Google isn't connected.)
	go calendar.Run(ctx)

	// A *goroutine* (go func...) runs concurrently with the rest of the program. The
	// server blocks while serving, so it runs in its own goroutine; errors come back over
	// a *channel* (chan), Go's built-in way for goroutines to communicate.
	serverErr := make(chan error, 1)
	go func() {
		logger.Info("backend listening", "addr", cfg.Addr, "version", version.Version,
			"ml_url", cfg.MLURL, "web_dir", cfg.WebDir, "data_dir", cfg.DataDir)
		serverErr <- srv.ListenAndServe()
	}()

	// select waits for whichever happens first: the server failing, or a stop signal.
	select {
	case err := <-serverErr:
		if !errors.Is(err, http.ErrServerClosed) {
			return err
		}
	case <-ctx.Done():
		logger.Info("shutting down")
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), cfg.ShutdownTimeout)
	defer cancel()
	return srv.Shutdown(shutdownCtx) // stop accepting, let in-flight requests finish
}

// checkHealth probes the running server's health endpoint, at the address it listens on.
func checkHealth() error {
	cfg, err := config.Load()
	if err != nil {
		return err
	}
	url, err := healthcheck.URLFor(cfg.Addr)
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	return healthcheck.Probe(ctx, http.DefaultClient, url)
}
