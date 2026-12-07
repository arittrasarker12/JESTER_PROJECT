import { spawn } from 'node:child_process';

const api = spawn(process.execPath, ['dev-api/server.mjs'], {
  stdio: 'inherit',
});

const vite = spawn('npx', ['vite', '--port', '5173'], {
  stdio: 'inherit',
  shell: process.platform === 'win32',
});

function shutdown() {
  api.kill();
  vite.kill();
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
api.on('exit', (code) => {
  if (code && code !== 0) process.exit(code);
});
vite.on('exit', (code) => {
  api.kill();
  process.exit(code ?? 0);
});
