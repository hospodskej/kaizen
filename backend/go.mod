// go.mod declares this folder as a Go *module*: a versioned unit of Go code.
// The module path is how other Go code would import it.
module github.com/hospodskej/kaizen/backend

// The minimum Go version this code needs.
go 1.27.0

// The Go release to build with: the newest patch release, because patch releases carry
// security fixes. If your installed Go is older, the go command downloads this one.
toolchain go1.27.4
