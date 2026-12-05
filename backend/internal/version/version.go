// Package version holds the build version of the backend.
//
// A Go *package* is a folder of .go files that share a name (here: version).
// Folders under internal/ can only be imported by code inside this module: it is Go's
// built-in way of saying "private implementation, not a public library".
package version

// Version is "dev" by default. Release builds replace it at compile time with:
//
//	go build -ldflags "-X github.com/hospodskej/kaizen/backend/internal/version.Version=0.1.0"
//
// It is a var (not a const) precisely so the linker can overwrite it.
var Version = "dev"
