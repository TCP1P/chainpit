'use strict';

const $ = id => document.getElementById(id);
const networks = {
  evm: ['Ethereum · EVM', 'Choose Copy as → Bash and paste it into your terminal. Run this Foundry command to confirm the chain ID.', 'cast chain-id --rpc-url "$RPC_URL"'],
  solana: ['Solana', 'Use the HTTP endpoint with solana-py. Import the base58 test key locally.'],
  bitcoin: ['Bitcoin · Regtest', 'Import the private descriptor into a regtest wallet and use the RPC endpoint for signed transactions.'],
  starknet: ['Starknet', 'Use the RPC URL with FullNodeClient in starknet-py. Sign with your predeployed player account.'],
  near: ['NEAR', 'Use the player account and test key to sign NEAR transactions locally.'],
  aptos: ['Aptos', 'Append /v1 to the endpoint for the Aptos REST client.'],
  sui: ['Sui', 'Connect the Sui CLI to the RPC URL. The test key uses Sui keystore format.'],
  cosmos: ['Cosmos', 'Use the CometBFT HTTP endpoint and the player mnemonic.'],
  ton: ['TON', 'Use the Wallet V4 key and submit signed messages with sendBoc.'],
  polkadot: ['Polkadot', 'Use the Substrate HTTP endpoint with the player seed.']
};
const stages = {
  proof: [1, 'Preparing your browser', 'Computing proof of work automatically.'],
  compiling: [2, 'Compiling contracts', 'Building the latest project locally.'],
  starting: [2, 'Starting your chain', 'Waiting for the simulator to come online.'],
  initializing: [3, 'Setting up your instance', 'Preparing accounts and initial chain state.'],
  deploying: [4, 'Deploying the challenge', 'Running the author’s setup script.'],
  verifying: [5, 'Verifying deployment', 'Checking the starting state before opening access.']
};
let busy = false;
let timer, polling, active, version = 0;

function message(id, text = '', tone = '') {
  $(id).textContent = text;
  $(id).dataset.tone = tone;
}

async function api(op, body) {
  const response = await fetch('/api/' + op, body ? {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Chainpit': '1'},
    body: JSON.stringify(body)
  } : {});
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

// Keep variable names fixed even when the author publishes arbitrary labels.
function connectionText(instance, format, includeKey) {
  const values = {
    RPC_URL: location.origin + instance.rpc,
    CHAIN: instance.chain,
    ...(instance.chainId != null && {CHAIN_ID: String(instance.chainId)}),
    PLAYER_ADDRESS: instance.player.address,
    TARGET: instance.target
  };
  if (includeKey) values.PLAYER_KEY = instance.player.key;
  if (Object.keys(instance.published || {}).length) {
    values.PUBLISHED_JSON = JSON.stringify(instance.published);
  }
  if (format === 'json') return JSON.stringify(values, null, 2);
  return Object.entries(values).map(([key, value]) => {
    if (format === 'python') return key + ' = ' + JSON.stringify(value);
    if (format === 'bash') return 'export ' + key + "='" + value.replaceAll("'", "'\\''") + "'";
    // Single-quoted dotenv values preserve dollar signs and spaces.
    return key + "='" + value.replaceAll('\\', '\\\\').replaceAll("'", "\\'") + "'";
  }).join('\n');
}

const manual = $('manual');
const selection = manual.querySelector('textarea');
let toastTimer, revealTimer;

function toggleFormats(open) {
  $('formats').hidden = !open;
  $('copy-as').setAttribute('aria-expanded', String(open));
  $('include-key').checked = false;
}

function closeFormats() {
  toggleFormats(false);
  $('copy-as').focus({preventScroll: true});
}

$('copy-as').onclick = () => toggleFormats($('formats').hidden);
document.addEventListener('pointerdown', event => {
  if (!$('export').contains(event.target)) toggleFormats(false);
});
$('export').onfocusout = event => {
  if (event.relatedTarget && !$('export').contains(event.relatedTarget)) toggleFormats(false);
};
$('export').onkeydown = event => {
  if (event.key === 'Escape') closeFormats();
};
manual.onclose = () => {
  clearTimeout(revealTimer);
  selection.value = '';
};

// HTTP has no async Clipboard API. Keep the copy inside the click gesture.
function copySelection(value) {
  const focus = document.activeElement;
  const text = document.createElement('textarea');
  text.readOnly = true;
  text.value = value;
  text.style.cssText = 'position:fixed;top:0;left:0;opacity:0;pointer-events:none';
  document.body.append(text);
  try {
    text.select();
    if (!document.execCommand('copy')) throw new Error('Copy unavailable');
  } finally {
    text.value = '';
    text.remove();
    focus?.focus({preventScroll: true});
  }
}

async function copyText(value, label, secret) {
  const current = active;
  try {
    if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(value);
    else copySelection(value);
    if (current !== active) return false;
    message('toast', label + ' copied');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => message('toast'), 2000);
    return true;
  } catch {
    if (current !== active) return false;
    if (secret && !confirm('Clipboard unavailable. Reveal your test key for 15 seconds?')) return false;
    selection.value = value;
    manual.showModal();
    selection.select();
    if (secret) revealTimer = setTimeout(() => manual.close(), 15000);
    return false;
  }
}

function field(parent, label, value, symbol = 'file') {
  const secret = symbol === 'key';
  const row = document.createElement('div');
  row.className = 'field';
  const content = document.createElement('div');
  const title = document.createElement('div');
  title.className = 'label';
  if (parent === 'fields') {
    title.innerHTML = '<svg aria-hidden="true"><use/></svg>';
    title.querySelector('use').setAttribute('href', '#' + symbol);
  }
  title.append(label);
  const code = document.createElement('code');
  code.textContent = secret ? '••••••••••••••••' : value;
  content.append(title, code);
  const button = document.createElement('button');
  button.title = 'Copy ' + label;
  button.setAttribute('aria-label', button.title);
  button.innerHTML = '<svg aria-hidden="true"><use href="#copy"/></svg>';
  if (parent === 'result') button.append('Copy flag');
  let reset;
  button.onclick = async () => {
    if (await copyText(value, label, secret)) {
      const icon = button.querySelector('use');
      icon.setAttribute('href', '#check');
      button.classList.add('copied');
      button.setAttribute('aria-label', label + ' copied');
      clearTimeout(reset);
      reset = setTimeout(() => {
        icon.setAttribute('href', '#copy');
        button.classList.remove('copied');
        button.setAttribute('aria-label', button.title);
      }, 1800);
    }
  };
  row.append(content, button);
  if (parent === 'fields' && !secret) {
    row.classList.add('copyable');
    row.onclick = event => {
      if (!button.contains(event.target) && window.getSelection().isCollapsed) button.click();
    };
  }
  $(parent).append(row);
}

function progress(stage) {
  document.body.dataset.phase = 'launching';
  const [step, title, help] = stages[stage];
  message('state', 'Launching');
  $('welcome').hidden = false;
  $('facts').hidden = true;
  $('workspace').hidden = $('start').hidden = true;
  $('progress').hidden = false;
  $('progress').value = step;
  message('launch-title', title);
  message('launch-help', help);
}

function countdown(instance, timeout) {
  const end = Date.now() + instance.ttl * 1000;
  function tick() {
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
    $('remaining').textContent = [Math.floor(left / 60), left % 60].map(n => String(n).padStart(2, '0')).join(':');
    $('remaining').classList.toggle('urgent', left < 120);
    $('lifetime').style.strokeDashoffset = 100 * (1 - Math.min(1, left / timeout));
    if (!left) {
      clearInterval(timer);
      clearInstance();
      message('notice', 'Your instance expired. Launch a fresh one to continue.', 'warn');
      refresh();
    }
  }
  timer = setInterval(tick, 1000);
  tick();
}

function clearInstance() {
  clearInterval(timer);
  active = undefined;
  document.body.dataset.phase = 'idle';
  toggleFormats(false);
  $('formats').onclick = null;
  manual.close();
  message('toast');
  $('lifetime').style.strokeDashoffset = 100;
  $('probe').onclick = null;
  $('probe').disabled = false;
  message('probe-result');
  $('workspace').hidden = true;
  for (const id of ['fields', 'example', 'result']) $(id).replaceChildren();
}

async function probe({chain, player, rpc}) {
  const button = $('probe');
  const start = performance.now();
  button.disabled = true;
  message('probe-result', 'Checking the player endpoint…');
  try {
    const signal = AbortSignal.timeout(8000);
    if (chain === 'aptos') {
      const url = rpc + '/v1/accounts/' + player.address + '/balance/0x1::aptos_coin::AptosCoin';
      const response = await fetch(url, {signal});
      if (!response.ok || !/^\d+$/.test(String(await response.json()))) throw new Error();
    } else {
      const [method, params = []] = {
        evm: ['eth_chainId'], solana: ['getBalance', [player.address]],
        starknet: ['starknet_chainId'], bitcoin: ['getblockcount'],
        near: ['status'], sui: ['suix_getBalance', [player.address]],
        cosmos: ['status', {}], polkadot: ['system_health'],
        ton: ['getAddressBalance', {address: player.address}]
      }[chain];
      const response = await fetch(rpc, {
        method: 'POST', headers: {'Content-Type': 'application/json'}, signal,
        body: JSON.stringify({jsonrpc: '2.0', id: 1, method, params})
      });
      if (!response.ok || (await response.json()).result == null) throw new Error();
    }
    const elapsed = Math.round(performance.now() - start);
    if (active === rpc) message('probe-result', 'Connected in ' + elapsed + ' ms.', 'success');
  } catch {
    if (active === rpc) message('probe-result', 'Endpoint unavailable. Check your connection and retry.', 'error');
  } finally {
    if (active === rpc) button.disabled = false;
  }
}

function render(status) {
  const {name, chain, objective, timeout, instance, stage} = status;
  $('facts').hidden = true;
  const [network, hint, example] = networks[chain];
  document.body.dataset.chain = chain;
  $('network-symbol').setAttribute('href', chain === 'evm' ? '#eth' : '#cube');
  message('guide-network', hint);
  $('guide-command').hidden = !example;
  message('guide-command', example || '');
  document.title = name + ' · Chainpit';
  message('title', name);
  message('chain', network);
  message('objective', objective || '');
  message('environment', status.development ? 'LOCAL DEVELOPMENT' : 'TCP1P / CTF');
  if (stage && !instance) {
    clearInstance();
    progress(stage);
    return;
  }
  $('progress').hidden = true;
  $('welcome').hidden = !!instance;
  $('start').hidden = !!instance;
  $('play-cli').hidden = !!instance || !/^https?:\/\/[a-z0-9.:[\]-]+$/i.test(location.origin);
  if (!instance) {
    if (active) {
      document.querySelector('dialog').close();
      message('notice', 'Your instance ended. Launch a fresh one to continue.', 'warn');
    }
    clearInstance();
    const duration = timeout % 60 ? timeout + ' seconds' : timeout / 60 + ' min';
    message('state');
    message('launch-title');
    message('launch-help');
    $('facts').hidden = false;
    message('duration', duration);
    message('start', 'Launch instance →');
    return;
  }
  if (active !== instance.rpc || instance.error) clearInstance();
  $('workspace').hidden = false;
  $('export').hidden = !!instance.error;
  const solved = $('result').dataset.tone === 'success' && !!$('result').textContent;
  document.body.dataset.phase = solved ? 'solved' : 'running';
  $('verify').hidden = !!instance.error || solved;
  $('probe').hidden = !!instance.error;
  if (instance.error) {
    message('state', 'Setup failed', 'error');
    message('remaining', '—');
    message('hint', 'Use chainpit shell to inspect this development instance.');
    message('notice', instance.error, 'error');
    return;
  }
  message('state', stage ? 'Rebuilding' : solved ? 'Solved' : 'Running', 'live');
  if (!active) {
    // Status can restore a successful launch after the POST response was lost.
    message('notice');
    active = instance.rpc;
    $('formats').onclick = event => {
      const button = event.target.closest('button[data-format]');
      if (!button) return;
      const includeKey = $('include-key').checked;
      const text = connectionText(instance, button.dataset.format, includeKey);
      closeFormats();
      copyText(text, button.textContent, includeKey);
    };
    $('probe').onclick = () => probe(instance);
    const endpoint = location.origin + instance.rpc;
    field('fields', 'RPC URL', endpoint, 'link');
    if (instance.chainId != null) field('fields', 'Chain ID', String(instance.chainId), 'hash');
    field('fields', 'Player address', instance.player.address, 'wallet');
    field('fields', 'Test key', instance.player.key, 'key');
    const target = {evm: 'Target contract', sui: 'Target package', aptos: 'Target package',
      cosmos: 'Target contract', near: 'Target contract', ton: 'Target contract', starknet: 'Target address',
      polkadot: 'Target contract', solana: 'Target program'};
    field('fields', target[chain] || 'Target account', instance.target, 'cube');
    for (const [key, value] of Object.entries(instance.published || {})) field('fields', key, value);
    message('hint', hint);
    if (example) field('example', 'Foundry', example);
  }
  clearInterval(timer);
  countdown(instance, timeout);
}

async function refresh() {
  clearTimeout(polling);
  const current = ++version;
  try {
    const status = await api('status');
    if (current !== version) return;
    if ($('state').textContent === 'Disconnected') message('notice');
    render(status);
    if (status.stage || status.development || active) {
      const delay = status.stage ? 500 : status.development ? 3000 : 15000;
      polling = setTimeout(refresh, delay);
    }
  } catch {
    if (current !== version) return;
    message('state', 'Disconnected', 'error');
    message('notice', 'Cannot reach Chainpit. Check your connection and retry.', 'error');
    if (!active) {
      $('facts').hidden = true;
      $('start').hidden = $('welcome').hidden = false;
      $('progress').hidden = true;
      message('launch-title', 'Server unavailable');
      message('launch-help', 'Start the challenge server or contact the organizer.');
      message('start', 'Retry connection');
      $('start').onclick = () => location.reload();
    } else polling = setTimeout(refresh, 3000);
  }
}

async function launch() {
  const {challenge} = await api('status');
  let nonce = 0;
  if (challenge) {
    progress('proof');
    nonce = await solveProof(challenge);
  }
  progress('starting');
  const current = ++version;
  async function poll() {
    try {
      const {stage} = await api('status');
      if (current === version && stage) progress(stage);
    } catch { /* The launch response is authoritative. */ }
    if (current === version) polling = setTimeout(poll, 450);
  }
  polling = setTimeout(poll, 350);
  await api('start', {nonce});
}

async function act(op) {
  if (busy) return;
  busy = true;
  ++version;
  clearTimeout(polling);
  clearInterval(timer);
  message('notice');
  message('result');
  const buttons = ['stop', 'restart', 'verify', 'start'].map($);
  buttons.forEach(b => { b.disabled = true; });
  try {
    if (op === 'verify') {
      message('result', 'Checking chain state…');
      const result = await api('flag', {});
      if (result.solved) {
        message('result', 'Challenge solved', 'success');
        field('result', 'Flag', result.flag);
        $('verify').hidden = true;
        $('result').querySelector('button').focus({preventScroll: true});
      } else message('result', 'Unsolved. Check again after your transaction confirms.', 'warn');
    } else {
      if (op === 'restart' || op === 'stop') {
        message('state', 'Stopping');
        await api('stop', {});
        clearInstance();
      }
      if (op !== 'stop') await launch();
    }
  } catch (error) {
    message('notice', error.message, 'error');
  } finally {
    await refresh();
    buttons.forEach(b => { b.disabled = false; });
    busy = false;
  }
}

const dialog = document.querySelector('dialog');
for (const op of ['restart', 'stop']) {
  $(op).onclick = () => {
    const label = op === 'restart' ? 'Restart' : 'Stop';
    message('confirm-title', label + ' this instance?');
    message('confirm', label + ' instance');
    dialog.returnValue = '';
    dialog.onclose = () => { if (dialog.returnValue === 'confirm') act(op); };
    dialog.showModal();
  };
}
$('start').onclick = () => act('start');
$('play-cli').onclick = () => copyText('chainpit play ' + location.origin, 'CLI command', false);
$('help').onclick = () => $('guide').showModal();
$('verify').onclick = () => act('verify');
if (location.protocol === 'file:') {
  message('state', 'Offline');
  message('launch-title', 'Start Chainpit to preview your challenge');
  message('launch-help', 'Run chainpit run in your project folder, then open the localhost URL printed in the terminal.');
} else refresh();
