// Tests live next to the code, in files ending in _test.go. Run them with: go test ./...
package config

import "testing"

func TestLoadDefaults(t *testing.T) {
	// t.Setenv sets a variable for this test only and restores it afterwards.
	t.Setenv("KAIZEN_ADDR", "")
	t.Setenv("KAIZEN_ML_URL", "")
	t.Setenv("KAIZEN_DATA_DIR", "")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() returned error: %v", err)
	}
	if cfg.Addr != "127.0.0.1:8080" {
		t.Errorf("Addr = %q, want localhost-only default", cfg.Addr)
	}
	if cfg.MLURL != "http://127.0.0.1:8001" {
		t.Errorf("MLURL = %q", cfg.MLURL)
	}
	if cfg.DataDir != "data" {
		t.Errorf("DataDir = %q, want data", cfg.DataDir)
	}
}

func TestLoadRejectsRelativeMLURL(t *testing.T) {
	t.Setenv("KAIZEN_ML_URL", "ml-service:8001")
	if _, err := Load(); err == nil {
		t.Fatal("expected an error for a URL without a scheme")
	}
}

func TestGoogleSettingsMustComeInPairs(t *testing.T) {
	t.Setenv("KAIZEN_GOOGLE_CLIENT_ID", "id-only")
	t.Setenv("KAIZEN_GOOGLE_CLIENT_SECRET", "")
	if _, err := Load(); err == nil {
		t.Error("a client id without a secret was accepted")
	}
	t.Setenv("KAIZEN_GOOGLE_CLIENT_SECRET", "secret")
	cfg, err := Load()
	if err != nil || cfg.GoogleRedirectURL != "http://127.0.0.1:8080/api/v1/google/callback" {
		t.Errorf("%+v, %v", cfg, err)
	}
	t.Setenv("KAIZEN_GOOGLE_REDIRECT_URL", "/api/v1/google/callback")
	if _, err := Load(); err == nil {
		t.Error("a relative redirect URL was accepted")
	}
}
