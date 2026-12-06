package google

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// ErrUnavailable wraps every failure talking to the Calendar API, so callers can tell
// "Google had a problem" from other errors with errors.Is.
var ErrUnavailable = errors.New("google calendar is unavailable")

// RemoteEvent is an event as Kaizen reads it from Google: the same shape as a planner
// event (a date, and a time unless it's all-day), plus Google's id for it.
type RemoteEvent struct {
	ID    string
	Title string
	Date  string // YYYY-MM-DD
	Time  string // HH:MM, or "" for all day
}

// maxTitle matches the planner's title limit (planner.MaxTitleLength).
const maxTitle = 200

// maxPages caps how many pages of events one listing reads (250 per page), so a huge
// calendar can't make a sync run forever.
const maxPages = 10

// call sends one Calendar API request with a valid access token and decodes the JSON
// answer into out (unless out is nil). If Google says the token is no longer valid
// (HTTP 401), it refreshes once and tries again.
func (c *Connection) call(ctx context.Context, method, path string, query url.Values, body, out any) error {
	for attempt := 0; attempt < 2; attempt++ {
		token, err := c.accessToken(ctx, attempt > 0)
		if err != nil {
			return err
		}

		var reader io.Reader
		if body != nil {
			raw, err := json.Marshal(body)
			if err != nil {
				return err
			}
			reader = bytes.NewReader(raw)
		}
		u := c.cfg.APIURL + path
		if len(query) > 0 {
			u += "?" + query.Encode()
		}
		req, err := http.NewRequestWithContext(ctx, method, u, reader)
		if err != nil {
			return err
		}
		req.Header.Set("Authorization", "Bearer "+token)
		if body != nil {
			req.Header.Set("Content-Type", "application/json")
		}

		resp, err := c.cfg.HTTP.Do(req)
		if err != nil {
			return fmt.Errorf("%w: %v", ErrUnavailable, err)
		}
		// A *closure* run right away: it reads and closes the body, so `defer` inside it
		// fires at the end of each attempt rather than at the end of the whole loop.
		retry, err := func() (bool, error) {
			defer resp.Body.Close()
			switch {
			case resp.StatusCode == http.StatusUnauthorized && attempt == 0:
				return true, nil
			case resp.StatusCode == http.StatusNotFound || resp.StatusCode == http.StatusGone:
				return false, errGone
			case resp.StatusCode >= 300:
				return false, fmt.Errorf("%w: HTTP %d from %s %s", ErrUnavailable, resp.StatusCode, method, path)
			case out == nil:
				return false, nil
			}
			// Read at most 5 MB of JSON.
			if err := json.NewDecoder(io.LimitReader(resp.Body, 5<<20)).Decode(out); err != nil {
				return false, fmt.Errorf("%w: unreadable answer: %v", ErrUnavailable, err)
			}
			return false, nil
		}()
		if !retry {
			return err
		}
	}
	return ErrNotConnected
}

// errGone is Google's 404/410: the thing asked about doesn't exist (any more).
var errGone = errors.New("not found at google")

// TimeZone returns the calendar's time zone, e.g. "Europe/Prague" (looked up once).
// New timed events need it: Kaizen's times are wall-clock times in your zone.
func (c *Connection) TimeZone(ctx context.Context) (string, error) {
	c.mu.Lock()
	zone := c.zone
	c.mu.Unlock()
	if zone != "" {
		return zone, nil
	}
	var cal struct {
		TimeZone string `json:"timeZone"`
	}
	if err := c.call(ctx, http.MethodGet, "/calendars/primary", nil, nil, &cal); err != nil {
		return "", err
	}
	if _, err := time.LoadLocation(cal.TimeZone); err != nil || cal.TimeZone == "" {
		cal.TimeZone = "UTC"
	}
	c.mu.Lock()
	c.zone = cal.TimeZone
	c.mu.Unlock()
	return cal.TimeZone, nil
}

// googleEvent is the part of Google's event JSON that Kaizen uses.
type googleEvent struct {
	ID      string `json:"id"`
	Status  string `json:"status"`
	Summary string `json:"summary"`
	Start   struct {
		Date     string `json:"date"`     // all-day events: "2026-12-24"
		DateTime string `json:"dateTime"` // timed events: "2026-12-08T18:30:00+01:00"
	} `json:"start"`
}

// ListEvents reads the events of your main calendar between two dates (YYYY-MM-DD).
// Repeating events come already expanded into their single occurrences
// (singleEvents=true): Google does that work, so Kaizen doesn't have to.
func (c *Connection) ListEvents(ctx context.Context, from, to string) ([]RemoteEvent, error) {
	var events []RemoteEvent
	pageToken := ""
	for page := 0; page < maxPages; page++ {
		q := url.Values{
			"timeMin":      {from + "T00:00:00Z"},
			"timeMax":      {to + "T23:59:59Z"},
			"singleEvents": {"true"},
			"orderBy":      {"startTime"},
			"maxResults":   {"250"},
		}
		if pageToken != "" {
			q.Set("pageToken", pageToken)
		}
		var resp struct {
			Items         []googleEvent `json:"items"`
			NextPageToken string        `json:"nextPageToken"`
		}
		if err := c.call(ctx, http.MethodGet, "/calendars/primary/events", q, nil, &resp); err != nil {
			return nil, err
		}
		for _, item := range resp.Items {
			if e, ok := toRemote(item); ok {
				events = append(events, e)
			}
		}
		if resp.NextPageToken == "" {
			break
		}
		pageToken = resp.NextPageToken
	}
	return events, nil
}

// toRemote converts Google's event to Kaizen's shape, or reports false for events to
// skip (cancelled, or with dates Kaizen can't read).
//
// Google writes timed events in the calendar's own time zone ("…T18:30:00+01:00"), so
// the date and the HH:MM can be read straight from the text: they're your local time.
func toRemote(g googleEvent) (RemoteEvent, bool) {
	if g.Status == "cancelled" || g.ID == "" {
		return RemoteEvent{}, false
	}
	e := RemoteEvent{ID: g.ID, Title: cleanTitle(g.Summary)}
	switch {
	case isDate(g.Start.Date):
		e.Date = g.Start.Date
	case len(g.Start.DateTime) >= 16 && isDate(g.Start.DateTime[:10]) && g.Start.DateTime[10] == 'T':
		e.Date = g.Start.DateTime[:10] // s[a:b] is the part of s from index a up to b
		e.Time = g.Start.DateTime[11:16]
		if _, err := time.Parse("15:04", e.Time); err != nil {
			return RemoteEvent{}, false
		}
	default:
		return RemoteEvent{}, false
	}
	return e, true
}

func isDate(s string) bool {
	_, err := time.Parse("2006-01-02", s)
	return err == nil && len(s) == 10
}

// cleanTitle makes a Google title fit Kaizen's rules: one line (control characters
// become spaces), at most maxTitle characters, never empty.
func cleanTitle(s string) string {
	s = strings.Map(func(r rune) rune { // Map applies a function to each character
		if unicode.IsControl(r) {
			return ' '
		}
		return r
	}, s)
	s = strings.Join(strings.Fields(s), " ") // also collapses runs of spaces
	if utf8.RuneCountInString(s) > maxTitle {
		s = string([]rune(s)[:maxTitle-1]) + "…"
	}
	if s == "" {
		return "(no title)"
	}
	return s
}

// InsertEvent creates an event in your main calendar and returns Google's id for it.
// All-day events (clock == "") last the day; timed ones get one hour.
func (c *Connection) InsertEvent(ctx context.Context, title, date, clock string) (string, error) {
	type when struct {
		Date     string `json:"date,omitempty"`
		DateTime string `json:"dateTime,omitempty"`
		TimeZone string `json:"timeZone,omitempty"`
	}
	body := struct {
		Summary string `json:"summary"`
		Start   when   `json:"start"`
		End     when   `json:"end"`
	}{Summary: title}

	if clock == "" {
		day, err := time.Parse("2006-01-02", date)
		if err != nil {
			return "", err
		}
		// Google's all-day end date is *exclusive*: a one-day event ends the next day.
		body.Start = when{Date: date}
		body.End = when{Date: day.AddDate(0, 0, 1).Format("2006-01-02")}
	} else {
		zone, err := c.TimeZone(ctx)
		if err != nil {
			return "", err
		}
		start, err := time.Parse("2006-01-02 15:04", date+" "+clock)
		if err != nil {
			return "", err
		}
		const layout = "2006-01-02T15:04:05"
		body.Start = when{DateTime: start.Format(layout), TimeZone: zone}
		body.End = when{DateTime: start.Add(time.Hour).Format(layout), TimeZone: zone}
	}

	var created struct {
		ID string `json:"id"`
	}
	if err := c.call(ctx, http.MethodPost, "/calendars/primary/events", nil, body, &created); err != nil {
		return "", err
	}
	if created.ID == "" {
		return "", fmt.Errorf("%w: no id for the new event", ErrUnavailable)
	}
	return created.ID, nil
}

// DeleteEvent removes an event from your main calendar. An event that's already gone
// counts as deleted.
func (c *Connection) DeleteEvent(ctx context.Context, id string) error {
	err := c.call(ctx, http.MethodDelete, "/calendars/primary/events/"+url.PathEscape(id), nil, nil, nil)
	if errors.Is(err, errGone) {
		return nil
	}
	return err
}
