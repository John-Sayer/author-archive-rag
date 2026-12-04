#!/usr/bin/env node
'use strict';

const path = require('node:path');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
const src = path.join(root, 'src');
const env = {
  ...process.env,
  PYTHONPATH: [src, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
  PYTHONIOENCODING: 'utf-8',
};

// Windows 上 python3 常是应用商店别名，优先 py 和 python
const candidates = process.env.PYTHON
  ? [process.env.PYTHON]
  : (process.platform === 'win32' ? ['py', 'python', 'python3'] : ['python3', 'python']);
let lastError = null;

for (const python of candidates) {
  const result = spawnSync(python, ['-m', 'archive_rag.cli', ...process.argv.slice(2)], {
    stdio: 'inherit',
    env,
  });
  if (result.error && result.error.code === 'ENOENT') {
    lastError = result.error;
    continue;
  }
  if (result.status === 9009) { // cmd: 找不到命令
    continue;
  }
  process.exit(result.status === null ? 1 : result.status);
}

console.error('找不到 Python 3.11 或更高版本。设置 PYTHON 环境变量指向解释器，或先安装 Python。');
if (lastError) console.error(String(lastError.message));
process.exit(127);
