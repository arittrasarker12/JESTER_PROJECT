import http from 'node:http';
import crypto from 'node:crypto';

const PORT = Number(process.env.DEV_API_PORT || 8000);
const nowIso = () => new Date().toISOString();
const staleIso = () => new Date(Date.now() - 8 * 3600 * 1000).toISOString();

const usersByEmail = new Map([
  [
    'admin@smartfuel.com',
    {
      id: 1,
      full_name: 'SmartFuel Admin',
      email: 'admin@smartfuel.com',
      phone: '+8801700000000',
      role: 'admin',
      password: 'Admin@12345',
    },
  ],
  [
    'customer@smartfuel.test',
    {
      id: 2,
      full_name: 'Rafi Customer',
      email: 'customer@smartfuel.test',
      phone: '+8801700000002',
      role: 'customer',
      password: 'password123',
    },
  ],
  [
    'station@smartfuel.test',
    {
      id: 3,
      full_name: 'Karim Manager',
      email: 'station@smartfuel.test',
      phone: '+8801700000003',
      role: 'station_manager',
      password: 'password123',
    },
  ],
  [
    'delivery@smartfuel.test',
    {
      id: 4,
      full_name: 'Hasan Rider',
      email: 'delivery@smartfuel.test',
      phone: '+8801700000004',
      role: 'delivery_partner',
      password: 'password123',
    },
  ],
]);

const tokens = new Map();
const resetTokens = new Map();

const state = {
  nextUserId: 5,
  nextStationId: 4,
  nextPartnerId: 2,
  nextVehicleId: 2,
  nextFillupId: 2,
  nextOrderId: 103,
  nextSaleId: 2,
  prices: [
    { fuel_grade: 'Petrol 92', price_per_liter: 125, updated_at: nowIso() },
    { fuel_grade: 'Octane 95', price_per_liter: 135, updated_at: nowIso() },
    { fuel_grade: 'Diesel', price_per_liter: 109, updated_at: nowIso() },
    { fuel_grade: 'CNG', price_per_liter: 43, updated_at: nowIso() },
  ],
  stations: [
    {
      id: 1,
      name: 'Gulshan Energy Station',
      address: 'Gulshan Avenue, Dhaka',
      license_number: 'LIC-101',
      latitude: 23.7925,
      longitude: 90.4078,
      average_rating: 4.7,
      verification_status: 'Verified',
      manager_name: 'Karim Manager',
      last_updated_at: nowIso(),
      fuels: [
        { fuel_grade: 'Petrol 92', status: 'Available', quantity_liters: 4200, updated_at: nowIso() },
        { fuel_grade: 'Octane 95', status: 'Low', quantity_liters: 380, updated_at: nowIso() },
        { fuel_grade: 'Diesel', status: 'Available', quantity_liters: 2900, updated_at: nowIso() },
        { fuel_grade: 'CNG', status: 'Available', quantity_liters: 1800, updated_at: nowIso() },
      ],
      ratings: [],
    },
    {
      id: 2,
      name: 'Dhanmondi Fuel Point',
      address: 'Satmasjid Road, Dhaka',
      license_number: 'LIC-102',
      latitude: 23.7461,
      longitude: 90.3742,
      average_rating: 4.3,
      verification_status: 'Verified',
      manager_name: 'Tariq Manager',
      last_updated_at: staleIso(),
      fuels: [
        { fuel_grade: 'Diesel', status: 'Out', quantity_liters: 0, updated_at: staleIso() },
        { fuel_grade: 'Petrol 92', status: 'Unknown', quantity_liters: 0, updated_at: staleIso() },
      ],
      ratings: [],
    },
    {
      id: 3,
      name: 'Uttara North Pump',
      address: 'Sector 11, Uttara',
      license_number: 'LIC-103',
      latitude: 23.8759,
      longitude: 90.3795,
      average_rating: 0,
      verification_status: 'Pending',
      manager_name: 'Sajib',
      last_updated_at: nowIso(),
      fuels: [],
      ratings: [],
    },
  ],
  partners: [
    {
      id: 1,
      full_name: 'Kabir Rider',
      email: 'kabir@dp.test',
      phone: '01711111111',
      vehicle_type: 'Motorcycle',
      vehicle_number: 'DHK-LA-4422',
      driving_license: 'DL-7788',
      verification_status: 'Pending',
    },
  ],
  vehicles: [
    {
      id: 1,
      owner_id: 2,
      name: 'Toyota Corolla',
      plate_number: 'DHK-GA-1234',
      fuel_grade: 'Octane 95',
      tank_capacity_liters: 50,
      avg_mileage_km_per_liter: 12,
    },
  ],
  fillups: [
    {
      id: 1,
      owner_id: 2,
      vehicle_id: 1,
      vehicle_name: 'Toyota Corolla',
      fuel_grade: 'Octane 95',
      liters: 30,
      odometer_km: 45200,
      total_cost: 4050,
      filled_at: nowIso(),
    },
  ],
  orders: [
    {
      id: 101,
      customer_id: 2,
      customer_name: 'Rafi Customer',
      customer_phone: '+8801700000002',
      station_id: 1,
      station_name: 'Gulshan Energy Station',
      station_address: 'Gulshan Avenue, Dhaka',
      delivery_partner_name: 'Hasan Rider',
      fuel_grade: 'Petrol 92',
      quantity_liters: 15,
      total_amount: 1925,
      delivery_address: 'Road 12, Banani, Dhaka',
      status: 'Pending',
      created_at: nowIso(),
    },
    {
      id: 102,
      customer_id: 2,
      customer_name: 'Rafi Customer',
      customer_phone: '+8801700000002',
      station_id: 1,
      station_name: 'Gulshan Energy Station',
      station_address: 'Gulshan Avenue, Dhaka',
      delivery_partner_name: null,
      fuel_grade: 'Octane 95',
      quantity_liters: 10,
      total_amount: 1400,
      delivery_address: 'Baridhara J Block, Dhaka',
      status: 'Ready for Pickup',
      created_at: nowIso(),
    },
  ],
  sales: [
    { id: 1, fuel_grade: 'Petrol 92', liters_sold: 25, total_amount: 3125, sold_at: nowIso() },
  ],
  dpStatus: 'Offline',
  settings: {
    low_stock_threshold_liters: 500,
    stale_stock_hours: 6,
    delivery_fee: 50,
    max_delivery_distance_km: 25,
    max_order_liters: 100,
  },
};

function sanitizeUser(u) {
  return {
    id: u.id,
    full_name: u.full_name,
    email: u.email,
    phone: u.phone,
    role: u.role,
  };
}

function issueToken(user) {
  const token = `dev-jwt-${crypto.randomBytes(12).toString('hex')}`;
  tokens.set(token, user.email);
  return token;
}

function readBody(req) {
  return new Promise((resolve) => {
    let data = '';
    req.on('data', (chunk) => (data += chunk));
    req.on('end', () => {
      try {
        resolve(data ? JSON.parse(data) : {});
      } catch {
        resolve({});
      }
    });
  });
}

function send(res, status, payload) {
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type,Authorization',
  });
  res.end(JSON.stringify(payload));
}

function getAuthUser(req) {
  const auth = req.headers.authorization || '';
  const token = auth.replace(/^Bearer\s+/i, '').trim();
  const email = tokens.get(token);
  if (!email) return null;
  return usersByEmail.get(email) || null;
}

const server = http.createServer(async (req, res) => {
  if (req.method === 'OPTIONS') return send(res, 204, {});

  const url = new URL(req.url, `http://127.0.0.1:${PORT}`);
  const path = url.pathname.replace(/^\/api(\/v1)?/, '');
  const body = ['POST', 'PUT', 'PATCH'].includes(req.method) ? await readBody(req) : {};

  // Auth
  if (path === '/auth/register' && req.method === 'POST') {
    const email = String(body.email || '').trim().toLowerCase();
    if (!email || !body.password) {
      return send(res, 422, { detail: 'Email and password are required.' });
    }
    if (usersByEmail.has(email)) {
      return send(res, 409, { detail: 'An account with this email already exists.' });
    }
    const role = body.role || 'customer';
    const user = {
      id: state.nextUserId++,
      full_name: body.full_name || email.split('@')[0],
      email,
      phone: body.phone || '',
      role,
      password: body.password,
    };
    usersByEmail.set(email, user);

    if (role === 'station_manager' && body.station) {
      state.stations.push({
        id: state.nextStationId++,
        name: body.station.name,
        address: body.station.address,
        license_number: body.station.license_number || '',
        latitude: Number(body.station.latitude || 23.8103),
        longitude: Number(body.station.longitude || 90.4125),
        average_rating: 0,
        verification_status: 'Pending',
        manager_name: user.full_name,
        last_updated_at: nowIso(),
        fuels: [],
        ratings: [],
      });
    }
    if (role === 'delivery_partner' && body.delivery_partner) {
      state.partners.push({
        id: state.nextPartnerId++,
        full_name: user.full_name,
        email: user.email,
        phone: user.phone,
        vehicle_type: body.delivery_partner.vehicle_type,
        vehicle_number: body.delivery_partner.vehicle_number,
        driving_license: body.delivery_partner.driving_license,
        verification_status: 'Pending',
      });
    }

    const access_token = issueToken(user);
    return send(res, 201, { access_token, token_type: 'bearer', user: sanitizeUser(user) });
  }

  if (path === '/auth/login' && req.method === 'POST') {
    const email = String(body.email || '').trim().toLowerCase();
    const user = usersByEmail.get(email);
    if (!user || (body.password && user.password !== body.password)) {
      return send(res, 401, { detail: 'Incorrect email or password.' });
    }
    const access_token = issueToken(user);
    return send(res, 200, { access_token, token_type: 'bearer', user: sanitizeUser(user) });
  }

  if (path === '/auth/forgot-password' && req.method === 'POST') {
    const email = String(body.email || '').trim().toLowerCase();
    const resetToken = `reset-${crypto.randomBytes(10).toString('hex')}`;
    if (usersByEmail.has(email)) {
      resetTokens.set(resetToken, email);
    }
    return send(res, 200, {
      message: 'Password reset token generated (local dev mode).',
      reset_token: resetToken,
    });
  }

  if (path === '/auth/reset-password' && req.method === 'POST') {
    const email = resetTokens.get(body.token);
    if (!email || !usersByEmail.has(email)) {
      return send(res, 400, { detail: 'Invalid or expired reset token.' });
    }
    const user = usersByEmail.get(email);
    user.password = body.new_password;
    resetTokens.delete(body.token);
    return send(res, 200, { message: 'Password reset successfully. You can now sign in.' });
  }

  if (path === '/auth/me' && req.method === 'GET') {
    const user = getAuthUser(req);
    if (!user) return send(res, 401, { detail: 'Not authenticated.' });
    return send(res, 200, sanitizeUser(user));
  }

  const currentUser = getAuthUser(req);
  if (!currentUser) return send(res, 401, { detail: 'Not authenticated.' });

  // Customer
  if (path === '/customer/dashboard') {
    return send(res, 200, {
      verified_stations_count: state.stations.filter((s) => s.verification_status === 'Verified').length,
      active_orders_count: state.orders.filter(
        (o) => !['Delivered', 'Cancelled', 'Rejected'].includes(o.status)
      ).length,
      vehicles_count: state.vehicles.length,
    });
  }
  if (path === '/stations' && req.method === 'GET') {
    return send(
      res,
      200,
      state.stations.filter((s) => s.verification_status === 'Verified')
    );
  }
  if (path === '/prices/official' || path === '/admin/prices') {
    return send(res, 200, state.prices);
  }
  if (path === '/stock/summary') {
    return send(res, 200, {
      updated_at: nowIso(),
      total_stations: state.stations.filter((s) => s.verification_status === 'Verified').length,
      by_grade: [
        { fuel_grade: 'Petrol 92', available_count: 1, low_count: 0, out_count: 0, unknown_count: 1, last_updated_at: staleIso() },
        { fuel_grade: 'Octane 95', available_count: 0, low_count: 1, out_count: 0, unknown_count: 0, last_updated_at: nowIso() },
        { fuel_grade: 'Diesel', available_count: 1, low_count: 0, out_count: 1, unknown_count: 0, last_updated_at: nowIso() },
      ],
    });
  }
  if (path === '/customer/recommendations') {
    return send(res, 200, [
      {
        station_id: 1,
        station_name: 'Gulshan Energy Station',
        predicted_status: 'Available',
        reason: 'High stock availability and top customer rating',
        rating: 4.7,
        distance_km: 2.1,
        last_updated_at: nowIso(),
      },
    ]);
  }
  if (path === '/customer/reminders') {
    return send(res, 200, [
      {
        id: 1,
        vehicle_name: state.vehicles[0]?.name || 'Vehicle',
        fuel_grade: state.vehicles[0]?.fuel_grade || 'Octane 95',
        predicted_days_left: 3,
        recommended_refuel_date: '2026-12-11',
        message: 'Estimated 3 days remaining before reaching 20% tank reserve.',
      },
    ]);
  }
  if (path === '/customer/vehicles' && req.method === 'GET') return send(res, 200, state.vehicles);
  if (path === '/customer/vehicles' && req.method === 'POST') {
    const veh = { id: state.nextVehicleId++, owner_id: currentUser.id, ...body };
    state.vehicles.push(veh);
    return send(res, 201, veh);
  }
  if (path === '/customer/fillups' && req.method === 'GET') return send(res, 200, state.fillups);
  if (path === '/customer/fillups' && req.method === 'POST') {
    const veh = state.vehicles.find((v) => String(v.id) === String(body.vehicle_id));
    const item = {
      id: state.nextFillupId++,
      owner_id: currentUser.id,
      vehicle_name: veh?.name || 'Vehicle',
      ...body,
      filled_at: nowIso(),
    };
    state.fillups.unshift(item);
    return send(res, 201, item);
  }
  if (path.match(/^\/stations\/\d+\/ratings$/) && req.method === 'POST') {
    const sid = Number(path.split('/')[2]);
    const st = state.stations.find((s) => s.id === sid);
    if (st) {
      st.ratings.push({ rating: Number(body.rating), comment: body.comment });
      const sum = st.ratings.reduce((acc, r) => acc + r.rating, 0);
      st.average_rating = Number((sum / st.ratings.length).toFixed(1));
    }
    return send(res, 201, { ok: true });
  }
  if (path === '/customer/orders' && req.method === 'GET') return send(res, 200, state.orders);
  if (path === '/customer/orders' && req.method === 'POST') {
    const st = state.stations.find((s) => String(s.id) === String(body.station_id));
    const price = state.prices.find((p) => p.fuel_grade === body.fuel_grade)?.price_per_liter || 125;
    const ord = {
      id: state.nextOrderId++,
      customer_id: currentUser.id,
      customer_name: currentUser.full_name,
      customer_phone: currentUser.phone,
      station_id: st?.id || 1,
      station_name: st?.name || 'Gulshan Energy Station',
      station_address: st?.address || 'Dhaka',
      delivery_partner_name: null,
      fuel_grade: body.fuel_grade,
      quantity_liters: Number(body.quantity_liters),
      total_amount: Number(body.quantity_liters) * price + state.settings.delivery_fee,
      delivery_address: body.delivery_address,
      status: 'Pending',
      created_at: nowIso(),
    };
    state.orders.unshift(ord);
    return send(res, 201, ord);
  }
  if (path.match(/^\/customer\/orders\/\d+\/cancel$/)) {
    const id = Number(path.split('/')[3]);
    const ord = state.orders.find((o) => o.id === id);
    if (ord) ord.status = 'Cancelled';
    return send(res, 200, ord || {});
  }

  // Station Manager
  if (path === '/station/dashboard') {
    return send(res, 200, {
      station_name: state.stations[0].name,
      address: state.stations[0].address,
      verification_status: state.stations[0].verification_status,
      today_sales_amount: state.sales.reduce((a, s) => a + Number(s.total_amount || 0), 0),
      today_sales_liters: state.sales.reduce((a, s) => a + Number(s.liters_sold || 0), 0),
      pending_orders_count: state.orders.filter((o) => o.status === 'Pending').length,
    });
  }
  if (path === '/station/inventory' && req.method === 'GET') return send(res, 200, state.stations[0].fuels);
  if (path.startsWith('/station/inventory/') && req.method === 'PUT') {
    const grade = decodeURIComponent(path.split('/')[3]);
    const existing = state.stations[0].fuels.find((f) => f.fuel_grade === grade);
    if (existing) Object.assign(existing, body, { updated_at: nowIso() });
    else state.stations[0].fuels.push({ fuel_grade: grade, ...body, updated_at: nowIso() });
    state.stations[0].last_updated_at = nowIso();
    return send(res, 200, { ok: true });
  }
  if (path === '/station/sales' && req.method === 'GET') return send(res, 200, state.sales);
  if (path === '/station/sales' && req.method === 'POST') {
    const sale = { id: state.nextSaleId++, ...body, sold_at: nowIso() };
    state.sales.unshift(sale);
    return send(res, 201, sale);
  }
  if (path === '/station/orders') return send(res, 200, state.orders);
  if (path.match(/^\/station\/orders\/\d+\/(accept|reject|ready)$/)) {
    const parts = path.split('/');
    const id = Number(parts[3]);
    const act = parts[4];
    const ord = state.orders.find((o) => o.id === id);
    if (ord) {
      ord.status = act === 'accept' ? 'Accepted' : act === 'reject' ? 'Rejected' : 'Ready for Pickup';
    }
    return send(res, 200, ord || {});
  }
  if (path === '/station/forecasts') {
    return send(res, 200, [
      { fuel_grade: 'Petrol 92', horizon: 'Next 24h', predicted_demand_liters: 1450, confidence: 'High' },
      { fuel_grade: 'Octane 95', horizon: 'Next 24h', predicted_demand_liters: 820, confidence: 'Medium' },
    ]);
  }
  if (path === '/station/alerts') {
    return send(res, 200, [
      { id: 1, fuel_grade: 'Octane 95', predicted_hours_until_empty: 6, message: 'Octane 95 projected to deplete in 6 hours' },
    ]);
  }

  // Delivery Partner
  if (path === '/delivery/dashboard') {
    return send(res, 200, {
      availability_status: state.dpStatus,
      available_requests_count: state.orders.filter((o) => o.status === 'Ready for Pickup').length,
      completed_deliveries_count: state.orders.filter((o) => o.status === 'Delivered').length,
    });
  }
  if (path === '/delivery/status') {
    state.dpStatus = body.status;
    return send(res, 200, { status: state.dpStatus });
  }
  if (path === '/delivery/requests') {
    return send(res, 200, state.orders.filter((o) => o.status === 'Ready for Pickup'));
  }
  if (path.match(/^\/delivery\/requests\/\d+\/accept$/)) {
    const id = Number(path.split('/')[3]);
    const ord = state.orders.find((o) => o.id === id);
    if (ord) {
      ord.status = 'Accepted';
      ord.delivery_partner_name = currentUser.full_name;
    }
    return send(res, 200, ord || {});
  }
  if (path === '/delivery/active') {
    return send(
      res,
      200,
      state.orders.filter((o) => ['Accepted', 'Picked Up', 'In Transit'].includes(o.status))
    );
  }
  if (path.match(/^\/delivery\/orders\/\d+\/status$/)) {
    const id = Number(path.split('/')[3]);
    const ord = state.orders.find((o) => o.id === id);
    if (ord) ord.status = body.status;
    return send(res, 200, ord || {});
  }
  if (path === '/delivery/history') {
    return send(res, 200, state.orders.filter((o) => o.status === 'Delivered'));
  }

  // Admin
  if (path === '/admin/dashboard') {
    return send(res, 200, {
      pending_stations_count: state.stations.filter((s) => s.verification_status === 'Pending').length,
      pending_partners_count: state.partners.filter((p) => p.verification_status === 'Pending').length,
      verified_stations_count: state.stations.filter((s) => s.verification_status === 'Verified').length,
      total_orders_count: state.orders.length,
      active_deliveries_count: state.orders.filter((o) => ['Picked Up', 'In Transit'].includes(o.status)).length,
    });
  }
  if (path === '/admin/stations') {
    const statusQ = url.searchParams.get('status');
    const list = statusQ
      ? state.stations.filter((s) => s.verification_status.toLowerCase() === statusQ.toLowerCase())
      : state.stations;
    return send(res, 200, list);
  }
  if (path.match(/^\/admin\/stations\/\d+\/(verify|reject)$/)) {
    const parts = path.split('/');
    const st = state.stations.find((s) => s.id === Number(parts[3]));
    if (st) st.verification_status = parts[4] === 'verify' ? 'Verified' : 'Rejected';
    return send(res, 200, st || {});
  }
  if (path === '/admin/delivery-partners') {
    const statusQ = url.searchParams.get('status');
    const list = statusQ
      ? state.partners.filter((p) => p.verification_status.toLowerCase() === statusQ.toLowerCase())
      : state.partners;
    return send(res, 200, list);
  }
  if (path.match(/^\/admin\/delivery-partners\/\d+\/(verify|reject)$/)) {
    const parts = path.split('/');
    const dp = state.partners.find((p) => p.id === Number(parts[3]));
    if (dp) dp.verification_status = parts[4] === 'verify' ? 'Verified' : 'Rejected';
    return send(res, 200, dp || {});
  }
  if (path.startsWith('/admin/prices/') && req.method === 'PUT') {
    const grade = decodeURIComponent(path.split('/')[3]);
    const item = state.prices.find((p) => p.fuel_grade === grade);
    if (item) {
      item.price_per_liter = Number(body.price_per_liter);
      item.updated_at = nowIso();
    } else {
      state.prices.push({
        fuel_grade: grade,
        price_per_liter: Number(body.price_per_liter),
        updated_at: nowIso(),
      });
    }
    return send(res, 200, { ok: true });
  }
  if (path === '/admin/settings' && req.method === 'GET') return send(res, 200, state.settings);
  if (path === '/admin/settings' && req.method === 'PUT') {
    Object.assign(state.settings, body);
    return send(res, 200, state.settings);
  }
  if (path === '/admin/monitoring/orders') {
    const statusQ = url.searchParams.get('status');
    const list = statusQ
      ? state.orders.filter((o) => o.status.toLowerCase() === statusQ.toLowerCase())
      : state.orders;
    return send(res, 200, list);
  }

  return send(res, 404, { detail: `Endpoint not implemented: ${req.method} ${path}` });
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`SmartFuel Node Dev API listening on http://localhost:${PORT}/api/v1`);
});
