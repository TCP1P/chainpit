// Use the same native TON packages as the installed simulator.
const load = process.env.CHAINPIT_TON
  ? require('node:module').createRequire(process.env.CHAINPIT_TON)
  : require;
const { WalletContractV4 } = load('@ton/ton');
const { external, beginCell, storeMessage, internal, toNano } = load('@ton/core');
const { key, target } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const secretKey = Buffer.from(key, 'hex');
const wallet = WalletContractV4.create({workchain: 0, publicKey: secretKey.subarray(32)});
const body = wallet.createTransfer({
  seqno: 0, secretKey,
  messages: [internal({
    to: target, value: toNano('0.05'), body: beginCell().storeUint(1, 32).endCell()
  })],
});
const message = external({to: wallet.address, init: wallet.init, body});
process.stdout.write(beginCell().store(storeMessage(message)).endCell().toBoc().toString('base64'));
