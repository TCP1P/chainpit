'use strict';

const $ = id => document.getElementById(id);
const networks = {
  evm: ['Ethereum · EVM', 'Set RPC_URL to the endpoint and confirm the chain ID with Foundry. Sign locally with the test key.', 'cast chain-id --rpc-url "$RPC_URL"'],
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

function field(parent, label, value, secret = false) {
  const row = document.createElement('div');
  row.className = 'field';
  const content = document.createElement('div');
  const title = document.createElement('div');
  title.className = 'label';
  title.textContent = label;
  const code = document.createElement('code');
  code.textContent = secret ? '••••••••••••••••' : value;
  content.append(title, code);
  const button = document.createElement('button');
  button.title = 'Copy ' + label;
  button.setAttribute('aria-label', button.title);
  button.innerHTML = '<svg aria-hidden="true"><use href="#copy"/></svg>';
  let reset;
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(value);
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
    } catch {
      if (secret && !confirm('Clipboard unavailable. Reveal your test key for 15 seconds?')) return;
      code.textContent = value;
      if (secret) setTimeout(() => { code.textContent = '••••••••••••••••'; }, 15000);
      message('notice', 'Clipboard unavailable. Select and copy the value manually.', 'warn');
    }
  };
  row.append(content, button);
  $(parent).append(row);
}

function progress(stage) {
  const [step, title, help] = stages[stage];
  message('state', 'Launching');
  $('welcome').hidden = false;
  $('workspace').hidden = $('start').hidden = true;
  $('progress').hidden = false;
  $('progress').value = step;
  message('launch-title', title);
  message('launch-help', help);
}

function countdown(instance, timeout) {
  const end = Date.now() + instance.ttl * 1000;
  $('lifetime').max = timeout;
  function tick() {
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
    $('remaining').textContent = [Math.floor(left / 60), left % 60].map(n => String(n).padStart(2, '0')).join(':');
    $('remaining').classList.toggle('urgent', left < 120);
    $('lifetime').value = left;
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
  const [network, hint, example] = networks[chain];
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
  if (!instance) {
    if (active) {
      document.querySelector('dialog').close();
      message('notice', 'Your instance ended. Launch a fresh one to continue.', 'warn');
    }
    clearInstance();
    const duration = timeout % 60 ? timeout + ' seconds' : timeout / 60 + ' min';
    message('state', 'Ready to launch');
    message('launch-title', 'Launch a private instance');
    message('launch-help', 'Start a local network with a funded test account. Your session lasts ' + duration + ' and resets when it expires.');
    message('start', 'Launch instance →');
    return;
  }
  if (active !== instance.rpc || instance.error) clearInstance();
  $('workspace').hidden = false;
  $('verify').hidden = !!instance.error;
  $('probe').hidden = !!instance.error;
  if (instance.error) {
    message('state', 'Setup failed', 'error');
    message('remaining', '—');
    message('hint', 'Use chainpit shell to inspect this development instance.');
    message('notice', instance.error, 'error');
    return;
  }
  message('state', stage ? 'Rebuilding' : 'Running', 'live');
  if (!active) {
    active = instance.rpc;
    $('probe').onclick = () => probe(instance);
    const endpoint = location.origin + instance.rpc;
    field('fields', 'RPC URL', endpoint);
    if (instance.chainId) field('fields', 'Chain ID', String(instance.chainId));
    field('fields', 'Player address', instance.player.address);
    field('fields', 'Test key', instance.player.key, true);
    const target = {evm: 'Target contract', sui: 'Target package', aptos: 'Target package',
      cosmos: 'Target contract', near: 'Target contract', ton: 'Target contract', starknet: 'Target address',
      polkadot: 'Target contract', solana: 'Target program'};
    field('fields', target[chain] || 'Target account', instance.target);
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
    if (!crypto.subtle) throw new Error('Use HTTPS or localhost to start proof of work.');
    progress('proof');
    const encoder = new TextEncoder();
    for (;; nonce++) {
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(challenge + ':' + nonce)));
      if (hash[0] === 0 && hash[1] < 4) break;
    }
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
$('verify').onclick = () => act('verify');
if (location.protocol === 'file:') {
  message('state', 'Offline');
  message('launch-title', 'Start Chainpit to preview your challenge');
  message('launch-help', 'Run chainpit run in your project folder, then open the localhost URL printed in the terminal.');
} else refresh();
