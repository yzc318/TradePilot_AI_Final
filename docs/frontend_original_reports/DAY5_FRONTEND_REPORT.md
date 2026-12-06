# TradePilot AI — Day 5 frontend implementation

## Delivered

- Added an AI explanation and advice area that consumes a server-issued `check_id`, renders explanation/opening/cautions/fact references, and supports copying the explanation.
- Added an experience-search area with result cards, source links, relevance, and copy action.
- Added loading, retry, error/degraded, and no-results states for both integrations.
- When advice generation is degraded, the page keeps the rule result visible and displays the backend's template explanation. It does not create a new rule status.
- When experience search fails, the page reports that no reference is available and provides a retry action.
- Kept demo-result disclaimers visible; community experience is labelled as auxiliary reference.

## Backend APIs integrated

- `POST /api/advice/generate`: `{ customer_id, check_id, language }`; displays the returned explanation, structured explanation, optional opening message, fact references, blocked actions, generation source, and degradation metadata.
- `POST /api/experience/search`: `{ customer_id, query, country_code?, limit }`; displays the backend's `entry_id`, `snippet`, `source_name`, `source_url`, scope, and relevance fields.
- `GET /api/customer/list`: loads backend customers when `VITE_USE_MOCK_API=false`; the page maps the paginated response to its view model.
- Existing time-check now follows the backend request contract without the fixture-only `demo_scenario` field. Advice runs only after the backend returns a `check_id`.

The supplied backend returns a template explanation when AI is unavailable and an in-process demo experience index. The UI preserves rule status and displays the returned provenance/degradation data.

## Verification

- `npm run build` was attempted but could not start because dependencies are not installed (`vue-tsc` is not recognized). Install dependencies with `npm install` and rerun the build in the project root.
