# SmartFuel FastAPI REST API Contract

Base URL configured via `VITE_API_BASE_URL` (default: `http://localhost:8000/api/v1`).
Authenticated requests include header: `Authorization: Bearer <access_token>`.

## Authentication
- `POST /auth/login` -> `{ email, password }` -> `{ access_token, user: { id, full_name, email, role } }`
- `POST /auth/register` -> `{ full_name, email, phone, password, role, station?, delivery_partner?, admin_invite_code? }` -> `{ access_token?, user?, message? }`
- `GET /auth/me` -> `{ id, full_name, email, role }`
- `POST /auth/forgot-password` -> `{ email }` -> `{ message, reset_token? }`
- `POST /auth/reset-password` -> `{ token, new_password }` -> `{ message }`

Roles: `customer`, `station_manager`, `delivery_partner`, `admin`.

## Customer Endpoints
- `GET /customer/dashboard` -> `{ verified_stations_count, active_orders_count, vehicles_count }`
- `GET /stations` (optional query: `fuel_grade`, `max_distance_km`, `lat`, `lng`) -> `[{ id, name, address, latitude, longitude, average_rating, distance_km?, last_updated_at, fuels: [{ fuel_grade, status, quantity_liters, official_price }] }]`
- `GET /prices/official` -> `[{ fuel_grade, price_per_liter, updated_at }]`
- `GET /stock/summary` -> `{ updated_at, total_stations, by_grade: [{ fuel_grade, available_count, low_count, out_count, unknown_count, last_updated_at }] }`
- `GET /customer/recommendations` -> `[{ station_id, station_name, predicted_status, reason, rating, distance_km, last_updated_at }]`
- `GET /customer/vehicles` / `POST /customer/vehicles`
- `GET /customer/fillups` / `POST /customer/fillups`
- `GET /customer/reminders` -> `[{ id, vehicle_name, fuel_grade, predicted_days_left, recommended_refuel_date, message }]`
- `POST /stations/{station_id}/ratings` -> `{ rating, comment }`
- `GET /customer/orders` / `POST /customer/orders` / `POST /customer/orders/{order_id}/cancel`

## Station Manager Endpoints
- `GET /station/dashboard` -> `{ station_name, address, verification_status, today_sales_amount, today_sales_liters, pending_orders_count }`
- `GET /station/inventory` -> `[{ fuel_grade, quantity_liters, status, updated_at }]`
- `PUT /station/inventory/{grade}` -> `{ quantity_liters, status }`
- `GET /station/sales` / `POST /station/sales` -> `{ fuel_grade, liters_sold, total_amount, notes }`
- `GET /station/orders`
- `POST /station/orders/{order_id}/accept`
- `POST /station/orders/{order_id}/reject` -> `{ reason }`
- `POST /station/orders/{order_id}/ready`
- `GET /station/forecasts` -> `[{ fuel_grade, horizon, predicted_demand_liters, confidence }]`
- `GET /station/alerts` -> `[{ id, fuel_grade, predicted_hours_until_empty, message }]`

## Delivery Partner Endpoints
- `GET /delivery/dashboard` -> `{ availability_status, available_requests_count, completed_deliveries_count }`
- `PATCH /delivery/status` -> `{ status }` (`Available` | `Offline`)
- `GET /delivery/requests`
- `POST /delivery/requests/{delivery_id}/accept`
- `GET /delivery/active`
- `PATCH /delivery/orders/{delivery_id}/status` -> `{ status }` (`Picked Up` | `In Transit` | `Delivered`)
- `GET /delivery/history`

## Admin Endpoints
- `GET /admin/dashboard` -> `{ pending_stations_count, pending_partners_count, verified_stations_count, total_orders_count, active_deliveries_count }`
- `GET /admin/stations` / `POST /admin/stations/{id}/verify` / `POST /admin/stations/{id}/reject`
- `GET /admin/delivery-partners` / `POST /admin/delivery-partners/{id}/verify` / `POST /admin/delivery-partners/{id}/reject`
- `GET /admin/prices` / `PUT /admin/prices/{grade}` -> `{ price_per_liter }`
- `GET /admin/settings` / `PUT /admin/settings` -> `{ low_stock_threshold_liters, stale_stock_hours, delivery_fee, max_delivery_distance_km, max_order_liters }`
- `GET /admin/monitoring/orders` (optional query: `status`)
