# Changelog — AAPL & INTC Catalyst Intelligence Dashboard

All significant changes documented in reverse chronological order.

---

## [1.0.3] — Session 12 · December 2026

### Bug fix — damaged CSVs and overlapping runs (`e16b76b`)

* `collect_market_snapshots.py` — CSVs are written to a `.tmp` file and then renamed, so a crash can no longer leave a half-written file.
* `collect_market_snapshots.py` — run lock (`data/raw/.collector.lock`) allows one pipeline run at a time. A second run exits with code 75. Leftover `.tmp` files are removed at the start of a run.
* `build_database.py` — a CSV that cannot be read is logged to stderr and skipped instead of stopping the whole load. It is tried again on the next run.

### Bug fix — GEX used strike instead of stock price (`e16b76b`)

* `build_silver.py` — dollar gamma is now `gamma × OI × spot² × 0.01 × 100`, using the latest close per ticker. It was `strike²`. Added a `spot` column to `gold_greeks_exposure`.

### Bug fix — 503 errors on first page load (`e16b76b`)

* `nginx.conf` — `/static/` is no longer rate limited. A first visit loads about 35 JS files, and about 13 were rejected with a 503, which broke the IV Stats cards.

### Bug fix — expired contracts counted in dashboard totals (`75d875c`)

* `build_silver.py` — new table `silver_options_current` holds only the contracts in each ticker's newest run. `gold_latest_snapshot`, `gold_pcr` and `gold_greeks_exposure` now read from it. `silver_options_latest` still keeps every contract for history.
* Result on the Dec 22 4:15 PM run: 4,387 current contracts and 0 expired, out of 23,829 in history.

### Bug fix — previous IV not comparable with current IV (`1eec51a`)

* `build_silver.py` — `prev_iv` averaged all calls at every strike, while `iv_current` averages calls and puts within 5% of the stock price. Both now come from `atm_iv_per_snapshot`, one run apart. AAPL's change on Dec 22 went from −38.6 to −3.6 points.

### Bug fix — wrong Prev Close, Open and Close in Contract Tracker (`b89ae63`)

* `3_Contract_Tracker.py` → `get_prev_close()` — uses the day before the one on the cards instead of `CURRENT_DATE`, which compared a day with itself on weekends and evenings.
* `3_Contract_Tracker.py` — AM/PM cutoff moved from hour 17 to hour 16, which works for both Mac (EST) and droplet (UTC) timestamps. Daily prices and the IV band ignore runs before hour 9.
* `3_Contract_Tracker.py` → `get_ohlc_history()` — uses the first morning price and last afternoon price (`ARG_MIN` / `ARG_MAX`) instead of the highest price in each half of the day.

### Bug fix — dashboard blocked scheduled runs from saving (`9f479f1`)

Root cause: the dashboard opened DuckDB once and never closed it. DuckDB allows one program at a time, so cron runs on the droplet saved their CSVs but could not update the database until someone pressed Refresh Data.

* `dashboard/utils.py` → `query()` — opens, reads and closes for every query. A lock makes visitors take turns.
* `db_connect.py` — new helper that waits up to 30 seconds when the database is busy. Used by the dashboard, `build_database.py` and `build_silver.py`.

### Bug fix — watchlist and raw CSVs lost on container rebuild (`fb62629`)

* `docker-compose.yml` — `watchlist.json` is now mounted at `/app/dashboard/watchlist.json`, where the dashboard reads it. It was mounted at `/app/watchlist.json`, so pins were saved inside the container.
* `docker-compose.yml` — added `./data:/app/data` so collected CSVs stay on the host.

**Droplet steps required when deploying:**

1. Before rebuilding, copy `/app/data` and `/app/dashboard/watchlist.json` out of the container. Both exist only inside it.
2. Rebuild the Streamlit image and restart nginx.
3. Run `build_database.py` and `build_silver.py` to load missed CSVs and rebuild the Silver and Gold tables.

**Known issue:** the droplet crontab is in UTC and set for summer time, so in winter runs happen at 8:50 AM and 3:00 PM New York time.

---

## [1.0.2] — Session 11 · October 2026

### Data — 10-year AAPL historical price ingested

* `notebooks/ingest_historical_price.ipynb` — one-off migration notebook. Loaded `notebooks/archive-5/AAPL.csv` (2,706 daily rows, Jan 2016 → Oct 2026) into `bronze_price_raw`. Steps: rename columns to match schema, drop `adjclose` and `ingested_at_utc`, compute `HV_20` and `HV_252` via rolling log-return std annualized by `sqrt(252)`, add synthetic `snapshot_time = Date 16:00:00` metadata, deduplicate against existing DB dates (610 already loaded, 2,096 new rows inserted), rebuild Silver and Gold. `silver_price_daily` now has 3,294 rows covering a full decade — `gold_iv_rank` IV percentile and IV rank are now meaningful with a 10-year baseline instead of 6 months.

### Bug fix — reverted `mid` column (pipeline stability)

* Rolled back `mid FLOAT` column from `bronze_options_raw` schema and all associated `mid_expr` logic in `build_database.py`. Root cause post-mortem: adding `mid` to the table schema (20 columns) while old CSVs had 18 data columns caused a positional column shift in the Bronze INSERT — `inTheMoney` landed in the `snapshot_time` (TIMESTAMP) slot → `BOOLEAN → TIMESTAMP` ConversionException. Additionally, a DuckDB version update on the droplet caused `read_csv_auto` to ignore `types={{'inTheMoney': 'VARCHAR'}}` override, auto-detecting True/False as BOOLEAN which made `LOWER(BOOLEAN)` fail. Fix: restored `build_database.py` and `3_Contract_Tracker.py` to pre-mid state via `git checkout fdbf5df`, dropped `mid` column from DB via `ALTER TABLE bronze_options_raw DROP COLUMN mid`. `mid` is still computed in `collect_market_snapshots.py` and saved to CSVs but not ingested — `build_database.py` ignores it by explicit column name listing.

---

## [1.0.1] — Session 10 continued · September 2026

### Feature — IV smile curve on Options Chain

* `2_Options_Chain.py` → `render_skew_chart()` — replaced bubble chart with clean IV smile curve. Calls rendered as blue `lines+markers`, puts as red `lines+markers`. Removed `volume` from SELECT, removed min-volume slider, removed bubble sizing math (`size_c`, `size_p`). Caption updated from "IV Skew · Bubble size = volume" to "IV Smile".

### Bug fix — DTE zone filter conflicting with specific expiry selection

* `2_Options_Chain.py` — DTE zone filter now skipped when a specific expiry is selected (`and selected_expiry == "ALL"` guard added). When a single expiry is chosen its DTE is already fixed — applying a zone filter on top always conflicts (e.g. Sep 28 '26 has DTE=1 but zone set to 30-60d returns zero rows). DTE zone only applies when expiry = ALL.

---

## [1.0.0] — Session 10 · September 2026

### Bug fix — stale Open / Prev Close prices (bid/ask midpoint)

Root cause: `lastPrice` only updates when a trade occurs. OTM options can go 30–60 minutes without a trade, so the 9:50 AM snapshot captures a stale `lastPrice` from the prior session. The Open card was showing yesterday's closing price instead of today's open.

* `collect_market_snapshots.py` — added `options_df["mid"] = (options_df["bid"] + options_df["ask"]) / 2` after chain concat. `mid` is a continuous bid/ask midpoint updated every few seconds by market makers regardless of whether a trade occurs. Added `"mid"` to `keep_cols` so it is saved to every CSV going forward.
* `build_database.py` — added `mid FLOAT` column to `bronze_options_raw` schema. INSERT uses `TRY_CAST(mid AS FLOAT)` — NULL-safe cast so old CSVs without a `mid` column return NULL instead of crashing.
* `3_Contract_Tracker.py` → `get_ohlc_data()` — switched open and close from `lastPrice` to `mid` with `lastPrice` fallback (`df["mid"].where(notna & > 0, other=df["lastPrice"])`). WHERE loosened from `lastPrice > 0` to `mid > 0 OR lastPrice > 0` to accept both old and new rows.
* `3_Contract_Tracker.py` → `get_prev_close()` — same `mid` preference: selects both `mid` and `lastPrice`, returns `mid` when valid, else `lastPrice`. WHERE updated to match.
* `3_Contract_Tracker.py` → `get_ohlc_history()` — SQL CTE Step 1 pivot updated to `COALESCE(NULLIF(mid, 0), lastPrice)` inside each `CASE WHEN HOUR` branch. `NULLIF(mid, 0)` converts a zero `mid` to NULL so COALESCE falls through to `lastPrice`. Old rows without a `mid` column also fall through naturally.

**Droplet migration required before deploy:**
```sql
ALTER TABLE bronze_options_raw ADD COLUMN IF NOT EXISTS mid FLOAT;
```

### Feature — pipeline shared utilities (`pipeline_utils.py`)

* `src/pipeline/pipeline_utils.py` — new shared module. Extracted duplicated code from `collect_market_snapshots.py` to avoid repeating it in the upcoming `collect_chain_snapshot.py`:
  * `TICKERS` — list of tracked underlyings
  * `MARKET_HOLIDAYS` — US NYSE holidays for 2026 and 2027
  * `is_market_open()` — timezone-safe weekday + holiday check (America/New_York)
  * `setup_logger(name)` — consistent log format across all pipeline scripts
  * `add_metadata(df, snapshot_time, ticker)` — tags every DataFrame with timestamp and ticker
  * `fetch_spot_price(asset, logger)` — yfinance spot price with error handling
  * `fetch_risk_free_rate(logger)` — live ^IRX T-bill rate with 4.3% fallback
* `collect_market_snapshots.py` — removed all extracted code; imports from `pipeline_utils` instead.

### Feature — contract switcher (multi-contract watchlist)

* `3_Contract_Tracker.py` — added `st.radio("Viewing contract", watchlist, horizontal=True)` above the OHLC cards. When the watchlist has more than one contract, a horizontal radio switcher lets you view each one individually. All downstream queries (OHLC, Greeks, charts, OI/Volume) use `active_contract` instead of the hardcoded `watchlist[0]`.

### Feature — Delta bar chart

* `3_Contract_Tracker.py` — Delta panel in the 2×2 grid now renders as a bar chart with per-bar coloring: green for positive delta (≥ 0), red for negative. Uses `go.Bar` with `marker_color` list. Delta panel flagged with `"bar": True` in the panels dict; bar panels are skipped in the scatter pass and rendered in a second pass.

### Feature — IV band chart (AM/PM shaded range)

* `3_Contract_Tracker.py` — IV panel in the 2×2 grid now renders as a shaded band showing the intraday IV range (AM vs PM). Three-trace approach: invisible lower bound → filled upper bound (`fill="tonexty"`, purple 20% opacity) → visible PM close line. AM/PM split uses `HOUR(snapshot_time) < 17` (UTC) consistent with OHLC filters.
* `3_Contract_Tracker.py` — added `get_iv_band(symbol)` — SQL groups by date with `MAX(CASE WHEN HOUR < 17 ...)` for AM IV and `MAX(CASE WHEN HOUR >= 17 ...)` for PM IV. IV panel flagged with `"band": True` in the panels dict; rendered in a third pass after scatter and bar passes.

### Pipeline — snapshot timing updated

* Droplet crontab updated: AM snapshot moved from 9:35 AM → 9:50 AM EDT (`50 13 * * 1-5`). PM snapshot moved from 4:15 PM → 4:00 PM EDT (`0 20 * * 1-5`). 9:50 AM gives 15 minutes for market makers to set tight bid/ask spreads and for mid to stabilise. 4:00 PM captures the final price before market close rather than after.

---

## [0.9.5] — Session 9 continued · September 2026

### Bug fixes — manual H/L form and OHLC cards (5 issues)

* `3_Contract_Tracker.py` — `INSERT OR REPLACE` is SQLite syntax; DuckDB requires `ON CONFLICT DO UPDATE SET`. Would have thrown a syntax error on every form submit. Fixed to `INSERT INTO ... ON CONFLICT (symbol, date) DO UPDATE SET`.
* `3_Contract_Tracker.py` — partial H/L save was corrupting existing data: saving only High wrote `low=0.0`, then saving only Low wrote `high=0.0`, erasing the previously saved value. Fixed with `CASE WHEN excluded.high > 0 THEN excluded.high ELSE manual_ohlc_overrides.high END` — only overwrites a field if the new value is > 0.
* `3_Contract_Tracker.py` — `f"${ohlc_today['open']:.2f}"` and `f"${ohlc_today['close']:.2f}"` raised `TypeError` when open/close was `None` (no AM or PM snapshot yet today). Added `is not None` guards with `"—"` fallback on both cards.
* `3_Contract_Tracker.py` — `get_prev_close()` was missing `@st.cache_data(ttl=60)`. Every Streamlit rerun (button click, sidebar change, auto-refresh) fired a new DB query. Added cache decorator matching all other helpers.
* `3_Contract_Tracker.py` — `if prev_close and ohlc_today["open"]:` and equivalent checks used float truthiness — `0.0` evaluates `False`, skipping the delta for near-zero priced options. Replaced all four checks with explicit `is not None`.

---

## [0.9.4] — Session 9 continued · September 2026

### Feature — 5-card OHLC layout with Prev Close as reference anchor

* `3_Contract_Tracker.py` — added `get_prev_close()` — queries the most recent PM snapshot (`HOUR >= 17`) before today (`DATE < CURRENT_DATE`) for the pinned contract. Returns `None` on first day of data.
* `3_Contract_Tracker.py` — replaced 4-card OHLC section with 5-card layout: Prev Close → Open → High → Low → Close. Prev Close is the primary reference point — no delta shown (it IS the baseline). Open shows overnight gap (Open − Prev Close). High/Low show delta from open; display "—" if no manual entry yet. Close shows session return (Close − Prev Close).
* High and Low are manual-entry only — pipeline captures only 2 snapshots/day so synthetic H/L is misleading. Cards prompt user to use the ✏️ form below until broker values are entered.

---

## [0.9.3] — Session 9 continued · September 2026

### Feature — Manual H/L override form in Contract Tracker

* `3_Contract_Tracker.py` — added `write_manual_hl()` with 3-attempt retry loop (`time.sleep(2)` between attempts). Pipeline holds DuckDB write lock for ~30s at 9:35 AM and 4:15 PM EST; retrying up to 6 seconds covers the lock window without surfacing errors to the user in normal conditions.
* `3_Contract_Tracker.py` — added `manual_ohlc_overrides` DuckDB table (`CREATE TABLE IF NOT EXISTS`) created on first form submit. Schema: `symbol VARCHAR, date DATE, high DOUBLE, low DOUBLE, PRIMARY KEY (symbol, date)`. `INSERT OR REPLACE` overwrites if user corrects a value already saved today.
* `3_Contract_Tracker.py` — added `✏️ Correct Today's H/L` expander below OHLC cards. Inputs pre-fill with any override already saved for today. Validates `high >= low` before writing. On success: clears `st.cache_data` and reruns so cards update immediately.
* `3_Contract_Tracker.py` — `import duckdb` and `import time` moved to top of file. `DB_PATH` added to utils import. Duplicate `import time` at bottom of file removed.
* Architecture note: uses a separate short-lived read-write connection for the form write while the rest of the dashboard stays on the existing `read_only=True` connection. Write lock held for milliseconds only.

---

## [0.9.2] — Session 9 continued · September 2026

### Bug fixes — full file scan (11 issues)

* `collect_market_snapshots.py` — `spot_price` fetch had no error guard; `.iloc[-1]` raised `IndexError` if yfinance returned empty history (network error, rate limit). Now checks `price_hist.empty` and returns `None` with a logged error instead of crashing.
* `collect_market_snapshots.py` — removed dead imports `numpy` and `scipy.stats.norm` — math lives in `option_metrics.py`; these were leftover from when Greeks were computed here.
* `collect_market_snapshots.py` — subprocess log calls after the collector loop used root `logging.info()` which has no handlers on the droplet. Added a named `pipeline_logger` with a configured `StreamHandler` so these lines actually appear in output.
* `option_metrics.py` — `pd.Timestamp.now(tz="America/New_York")` was inside `iterrows()` loop — called 500+ times per chain. Moved before the loop so all rows in the same batch share the same reference time and T is consistent across contracts.
* `2_Options_Chain.py` — term structure DTE used `Timestamp.today()` which includes the current time. At 2:30 PM, `(tomorrow_midnight - today_2:30pm).days = 0`, making next-day options show DTE=0. Fixed to `Timestamp(date_type.today())` which forces midnight.
* `app.py` — `row.get("prev_iv")` returned `None` if column missing, `pandas.notna(None)` returned `True`, then `row["prev_iv"]` raised `KeyError`. Fixed to `"prev_iv" in row and pandas.notna(row["prev_iv"])`.
* `app.py` — `import time` was inside the auto-refresh block at the bottom of the file. Moved to the top with other imports.
* `3_Contract_Tracker.py` — `watchlist.json` write had no try/except. Docker volume read-only or disk full would silently lose the watchlist on restart. Wrapped in try/except with `st.warning()`.
* `3_Contract_Tracker.py` — `if x_start and x_end` evaluated Timestamp as boolean. Replaced with `if x_start is not None and x_end is not None` for explicit intent.

---

## [0.9.1] — Session 9 continued · September 2026

### Optimization — prev_iv moved from Bronze runtime scan to Gold layer

* `build_silver.py` — added `prev_iv_cte` to the `gold_iv_rank` query. Uses `ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY MAX(snapshot_time) DESC)` to rank market-hours snapshots newest to oldest, selects the second most recent (`rn=2`), and averages its call IV. Result stored as `prev_iv` column in `gold_iv_rank`.
* `app.py` — removed 13-line `prev_df` Bronze subquery from `render_iv_cards()`. Replaced with `float(row["prev_iv"])` read from the Gold row already in memory. Eliminates a full 467k-row `bronze_options_raw` scan on every dashboard page load.
* `app.py` — uses `pandas.notna(row.get("prev_iv"))` guard so `None` is handled gracefully when only one snapshot exists (e.g. first run of the day).

### Bug fix — pipeline running on 2027 market holidays

* `collect_market_snapshots.py` — `MARKET_HOLIDAYS` only contained 2026 dates. Pipeline would have run on every 2027 holiday (New Year's, MLK, Presidents Day, etc.) and collected garbage pre-market snapshots. Added all 2027 NYSE holidays with observed-date notes (e.g. July 4 falls on Sunday → observed Monday July 5).

### Bug fix — `Timestamp.now()` UTC offset in Options Chain

* `2_Options_Chain.py` — catalyst DTE calculation used `pandas.Timestamp.now()` which returns UTC on the droplet. After 8 PM EDT this made `now()` be already tomorrow in UTC, causing DTE to show one day short. Fixed to `pandas.Timestamp.today()` which returns midnight of the local calendar date regardless of timezone.

---

## [0.9.0] — Session 9 · September 2026

### Bug fix — gold_iv_rank using wrong historical spot price

* `build_silver.py` — `gold_iv_rank` CTE was joining every historical snapshot to `MAX(Date)` spot price (today's closing price ~$325). Snapshots from May 2024 when AAPL was at $171 were therefore looking for ATM strikes in the $318–$331 range — matching deep OTM contracts with near-zero IV. This poisoned the entire iv_rank baseline, causing IV to display as 0.7% when real IV was ~27%.
* Fix: changed spot join from `p.Date = (SELECT MAX(Date) ...)` to `p.Date = DATE(o.snapshot_time)` so each snapshot uses its own historical closing price to determine ATM strikes.
* Also raised IV floor filter from `impliedVolatility > 0` to `impliedVolatility > 0.05` (5%) as a permanent safeguard against stale pre-market snapshots returning near-zero IV.
* After fix: iv_current = 58.4%, iv_rank = 40.6%, snapshot_count = 128 (was 0.7%, poisoned baseline, 95 snapshots).

### Feature — Contract Tracker 2×2 small multiples grid

* `3_Contract_Tracker.py` — replaced single chart + overlay radio (Price+IV / Delta / Theta / Gamma) with a 2×2 grid showing all four metrics simultaneously. Panels: Price ($), IV %, Δ Delta, Θ Theta. All panels share x-axis so pan/zoom moves all four in sync. Catalyst vlines drawn on all four panels.
* Removed overlay radio button — no longer needed.

### Feature — Step chart for all line traces

* `3_Contract_Tracker.py` — all line chart traces now use `shape="hv"` (step chart). Flat line between snapshots is honest about the fact that we only have 2 data points per day. Marker size increased from 5 to 8 for all traces so each actual snapshot is clearly visible.

---

## [0.8.0] — Session 8 · August 2026

### Bug fix — UTC timestamp hour filters in Contract Tracker

* `3_Contract_Tracker.py` — all `HOUR(snapshot_time) BETWEEN 9 AND 18` filters extended to `BETWEEN 9 AND 23`. The pipeline previously ran on the Mac (EST timestamps), so the 4:15 PM snapshot was stored as hour 16. After moving to the droplet (UTC), it is stored as hour 21, which the old upper bound of 18 excluded. Greeks and IV were being read from the 9:35 AM snapshot only, which often shows near-zero values for deep OTM contracts.
* `3_Contract_Tracker.py` — `get_ohlc_data` morning/afternoon split changed from `hour < 12 / >= 12` to `hour < 17 / >= 17`. The 9:35 AM EST snapshot is hour 13 UTC — the old threshold put it in the afternoon bucket alongside the 4:15 PM snapshot (hour 21 UTC), causing open to always equal close. Now morning correctly captures hour 13 and afternoon captures hour 21.
* `3_Contract_Tracker.py` — fixed remaining `BETWEEN 9 AND 18` in the correlated dedup subquery inside `get_contract_history`, missed in the initial pass.
* `3_Contract_Tracker.py` — removed Python `##` comment from inside a triple-quoted SQL string; DuckDB received it as literal SQL text and threw a parser error (`syntax error at or near "#"`). Comments inside SQL strings must use `--` (SQL syntax) or be placed outside the string.

---

## [0.7.0] — Session 7 · August 2026

### Pipeline — moved to droplet cron job

* Diagnosed data collection gap (Aug 19–24): Mac LaunchAgent only fires when the Mac is on; droplet runs 24/7
* Removed dependency on Mac for pipeline execution
* Added two cron entries on the droplet running as root:
  * `35 13 * * 1-5` — 9:35 AM EST (13:35 UTC) — market open snapshot
  * `15 21 * * 1-5` — 4:15 PM EST (21:15 UTC) — market close snapshot
* Both entries run `docker exec catalyst_dashboard python src/pipeline/collect_market_snapshots.py` inside the running container

---

## [0.6.0] — Session 6 · August 2026

### GEX formula fix

* `build_silver.py` — upgraded `net_gamma_notional`, `call_gamma_notional`, and `put_gamma_notional` from simple notional (`gamma × OI × strike × 100`) to proper dollar gamma per 1% move (`gamma × OI × strike² × 0.01 × 100`). Higher-priced strikes were previously underweighted relative to their true hedging impact.
* `build_silver.py` — `net_gamma` and `net_gamma_notional` now flip sign for puts. Dealers are short gamma on put positions, so put GEX subtracts from net. The previous formula added calls and puts as both positive, overstating net GEX and hiding the gamma flip level.
* Requires `docker exec catalyst_dashboard python src/pipeline/build_silver.py` on the droplet to rebuild `gold_greeks_exposure` with corrected values.

---

## [0.5.0] — Session 5 · August 2026

### Production deployment

* `requirements.txt` — pinned exact versions of all dependencies for reproducible builds
* `Dockerfile` — containerized Streamlit app on `python:3.11-slim`, layer-cached pip install so code changes don't re-run pip
* `docker-compose.yml` — orchestrates Streamlit + Nginx on a private bridge network; DuckDB and watchlist mounted as host volumes
* `nginx.conf` — reverse proxy with TLS 1.2/1.3, ECDHE cipher suites (Perfect Forward Secrecy), rate limiting (token bucket 10r/s burst=20), security headers (HSTS, X-Frame-Options, nosniff, Referrer-Policy), Slow Loris protection, WebSocket passthrough for Streamlit live updates
* `.dockerignore` — excludes database, git history, notebooks, and dev-only directories from image
* Deployed to DigitalOcean Ubuntu droplet (NYC1, $6/mo) — Docker + Nginx running in containers
* SSL via Let's Encrypt / Certbot — dashboard live at `catalyst.luislimon.dev`
* Cloudflare registered domain and DNS — `catalyst.luislimon.dev` points to droplet

### Pipeline fixes (discovered during Docker deployment)

* `requirements.txt` — `yfinance` was missing entirely; Docker built the image without it causing `ModuleNotFoundError` on first pipeline run. Added `yfinance==0.2.66`. Also removed a duplicate `yfinance==0.2.54` entry from a previous session that was causing a pip dependency conflict.
* `collect_market_snapshots.py` — replaced hardcoded `/opt/anaconda3/bin/python3` with `sys.executable` — the Mac's Anaconda path doesn't exist inside Docker, causing `FileNotFoundError` when the pipeline tried to chain `build_database.py` as a subprocess
* `docker-compose.yml` — removed `:ro` (read-only) flag from DuckDB volume mount — the pipeline needs write access to update the database after each collection run; the dashboard only reads but the pipeline writes

### Dashboard fix

* `2_Options_Chain.py` — added `df = df[df["dte"] >= 0]` to filter out expired contracts; negative DTE rows (already-expired expiries stored in the database) were showing in the options chain table

---

## [0.4.0] — Session 4 · July 2026

### Dashboard — Goals 7–8 and multipage split

* **Goal 7** — Catalyst event markers: WWDC and iPhone Launch overlaid on term structure chart as dotted vertical lines, converted from calendar dates to DTE for x-axis positioning
* **Goal 8** — Split monolithic `app.py` into multipage layout: Market Overview / Options Chain / Contract Tracker / Distribution Analysis
* `2_Options_Chain.py` — ladder view using hash table keyed by `(strike, expiry, dte)` — one row per strike with calls on left, puts on right, ATM row highlighted gold, ITM calls shaded green, ITM puts shaded red, Skew column showing IV difference between sides
* `2_Options_Chain.py` — IV term structure chart: DTE on x-axis, volume-weighted ATM IV bubbles, slope bars (green = contango, red = backwardation), catalyst event markers as vertical dotted lines
* `2_Options_Chain.py` — IV skew chart by strike with volume bubble sizing — larger bubble = more liquid = more trustworthy IV reading
* `3_Contract_Tracker.py` — OI and Volume bar charts added alongside existing price/IV/delta line chart

### Bug fixes

* Options Chain calls/puts filter returning wrong option type
* IV metric cards truncating long values
* IV line chart showing raw decimal instead of percentage
* PCR table showing `None` in OI column
* GEX chart caption text incorrect
* Options Chain defaulting to wrong expiry on load
* GEX chart missing permanent spot price label
* PCR table ALL row not visually separated from expiry rows
* IV gauge missing direction indicator (▲/▼ vs previous snapshot)

---

## [0.3.0] — Session 3 · June 2026

### Dashboard — Goals 1–6

* Built `dashboard/app.py` — Streamlit dashboard with dark terminal theme
* **Goal 1** — Foundation: DuckDB connection, ticker toggle (AAPL/INTC), auto-refresh timer, sidebar controls
* **Goal 2** — IV Rank Gauge: Plotly gauge with color-coded quartile zones, metric row (IV current, range, percentile, Z-score), snapshot caption
* **Goal 3** — PCR Table: Put/call ratio by expiry, color-coded by threshold (0.7/1.0), ALL row pinned to bottom, expiry formatted as `Jun 20 '26`
* **Goal 4** — GEX Bar Chart: Net gamma by strike, spot price overlay, expiry selector, ±20% strike filter, bars colored blue (long) / red (short)
* **Goal 5** — Options Chain Table: Filterable by expiry, call/put, ±% strike range, ITM rows highlighted green, NaN Greeks shown as `—`
* **Goal 6** — Contract Tracker: Watchlist with session state, select by expiry/strike/type, multi-line chart, metric toggle (Price/IV/Delta)

### Pipeline automation

* `collect_market_snapshots.py` — updated `__main__` to loop through all `TICKERS` (AAPL + INTC) instead of hardcoded AAPL only
* `collect_market_snapshots.py` — added `subprocess.run` calls after collection to automatically chain `build_database.py` → `build_silver.py`
* LaunchAgent `com.luislimon.market-data-collector.plist` — added 9:35 AM open trigger alongside existing 4:15 PM close trigger for open/close snapshots

### Data quality fix

* `build_silver.py` — filter `ask < bid` rows during Silver promotion instead of crashing on assertion. Downgraded to WARNING log.

### Git hygiene

* `.gitignore` — added `*.duckdb`, `*.duckdb.wal`, raw CSV exclusions

---

## [0.2.0] — Session 2 · May 2026

### Pipeline expansion

* `collect_market_snapshots.py` — expanded from AAPL-only to multi-ticker `TICKERS` list (`["AAPL", "INTC"]`)
* `collect_market_snapshots.py` — full options chain collection (all expiries, no slice limit)
* `option_metrics.py` — Black-Scholes Greeks with timezone-safe T calculation anchored to 4 PM expiry close
* `price_metrics.py` — HV_20 and HV_252 historical volatility, OHLC cleaning

### Database — Bronze → Silver → Gold

* `build_database.py` — Bronze ingestion with source file deduplication
* `build_silver.py` — Silver validation suite (nulls, duplicates, price logic, schema checks)
* Five Gold tables built:
  * `gold_latest_snapshot` — one row per contract joined to most recent price close, HV_20, HV_252
  * `gold_pcr` — put/call ratio by expiry and ticker aggregate (volume + OI)
  * `gold_iv_rank` — ATM IV rank and percentile across all historical snapshots
  * `gold_greeks_exposure` — net delta and gamma by strike and expiry (raw + notional dollars)

---

## [0.1.0] — Session 1 · May 2026

### Initial setup

* Repo initialized with Bronze → Silver → Gold medallion architecture
* `collect_market_snapshots.py` — initial AAPL-only collector via yfinance
* LaunchAgent configured to fire at 16:15 Monday–Friday
* `data/raw/price/` and `data/raw/options/` directories established
* DuckDB chosen as the local warehouse (`appl_catalyst.duckdb`)
* `notebooks/01_yfinance_data_check.ipynb` — initial data exploration
