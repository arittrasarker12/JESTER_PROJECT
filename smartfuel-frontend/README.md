# SmartFuel Frontend

React.js + Tailwind CSS + React Router + Leaflet/OpenStreetMap frontend for the **AI-Based SmartFuel** platform.

## Setup

1. Copy `.env.example` to `.env` and configure your FastAPI backend URL:
   ```bash
   cp .env.example .env
   ```
   Default: `VITE_API_BASE_URL=http://localhost:8000/api/v1`

2. Install dependencies and start:
   - **With FastAPI backend running on port `8000`:**
     ```bash
     npm install
     npm run dev
     ```
   - **Frontend-only mode (no Python required — uses Node local dev API on port `8000`):**
     ```bash
     npm install
     npm run dev:solo
     ```

3. Run automated tests:
   ```bash
   npm test
   ```

4. Build for production:
   ```bash
   npm run build
   ```

## Role Portals

- **Customer** (`/customer`): Dashboard, interactive Leaflet/OpenStreetMap station map, fuel availability (`Available`, `Low`, `Out`, `Unknown`), grade & distance filters, official prices, 6-hour stale stock badges, AI station recommendations & refueling reminders (`Prediction` badge), vehicles & fill-up history, station ratings, Cash-on-Delivery orders & cancellation.
- **Station Manager** (`/station`): Dashboard with AI demand forecasts & stock-out alerts (`Prediction` badge), fuel inventory updates by grade, pump sales logging, incoming order acceptance/rejection & Ready-for-Pickup updates.
- **Delivery Partner** (`/delivery`): `Available`/`Offline` status toggle, available delivery requests, pickup & customer delivery details, status progression (`Picked Up`, `In Transit`, `Delivered`), delivery history.
- **Admin** (`/admin`): Dashboard overview, station & delivery partner verification/rejection, official fuel prices management, alert thresholds & delivery settings, order & delivery monitoring.

## SRS Scope Notes

- **Excluded per SRS**: Online payment gateways and live GPS rider tracking are intentionally not implemented. Fuel delivery orders use Cash on Delivery.
- See [API_CONTRACT.md](./API_CONTRACT.md) for the expected FastAPI REST endpoints and payload shapes.
