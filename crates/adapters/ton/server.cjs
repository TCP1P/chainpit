// One isolated TON sandbox per player.
const { Blockchain } = require('@ton/sandbox');
const { Address, Cell, beginCell, contractAddress } = require('@ton/core');
const { WalletContractV4 } = require('@ton/ton');
const { keyPairFromSeed } = require('@ton/crypto');
const http = require('node:http');
const { randomBytes } = require('node:crypto');
const fs = require('node:fs');

async function start() {
  const chain = await Blockchain.create();
  const bank = await chain.treasury('bank');
  const kp = keyPairFromSeed(randomBytes(32));
  const wallet = chain.openContract(WalletContractV4.create({workchain:0,publicKey:kp.publicKey}));
  const target = new Address(0,randomBytes(32));
  const allocation = BigInt(JSON.parse(fs.readFileSync('allocations.json', 'utf8')).player);
  await bank.send({to:wallet.address,value:allocation,bounce:false});
  if ((await chain.getContract(wallet.address)).balance !== allocation) throw Error('Player funding mismatch');
  fs.writeFileSync('setup.json',JSON.stringify({
    accounts:{player:{address:wallet.address.toString(),key:kp.secretKey.toString('hex')},
              deployer:{address:bank.address.toString(),key:''}},
    target:target.toString({bounceable:false}),
    published:{Goal:'Transfer at least 1 TON to the target. Use Wallet V4 and a non-bouncing internal message.'}
  }),{mode:0o600});
  let provisioning = true;
  async function dispatch(method, params) {
    switch (method) {
    case 'chainpit_seal':
      provisioning = false;
      return true;
    case 'chainpit_deploy': {
      if (!provisioning) throw Error('Setup has ended');
      const init = {
        code: Cell.fromBase64(params.code),
        data: params.data ? Cell.fromBase64(params.data)
          : beginCell().storeAddress(wallet.address).storeBit(false).endCell()
      };
      const to = contractAddress(0, init);
      const body = params.body ? Cell.fromBase64(params.body) : Cell.EMPTY;
      const result = await bank.send({to, init, body, value: BigInt(params.value)});
      const deploy = result.transactions.find(tx => tx.inMessage?.info.dest?.equals(to));
      if (!deploy || deploy.description.aborted || deploy.endStatus !== 'active') {
        throw Error('Deployment did not activate the contract');
      }
      return {address:to.toString(), transaction:deploy.hash().toString('hex')};
    }
    case 'runGetMethod': {
      if (params.stack?.length) throw Error('Only zero-argument getters are supported');
      const result = await chain.runGetMethod(Address.parse(params.address), params.method);
      const stack = result.stack.map(item => {
        if (item.type !== 'int') throw Error('Expected integer getter result');
        const n = item.value;
        return ['num', n < 0n ? '-0x' + (-n).toString(16) : '0x' + n.toString(16)];
      });
      return {exit_code: result.exitCode, stack};
    }
    case 'getMasterchainInfo': return {last:{workchain:-1,seqno:chain.now ?? 0}};
    case 'getAddressBalance':
    case 'getAddressInformation': {
      const account = await chain.getContract(Address.parse(params.address));
      const balance = account.balance.toString();
      return method === 'getAddressBalance' ? balance : {balance,state:account.accountState?.type};
    }
    case 'sendBoc': {
      const message=Cell.fromBase64(params.boc);
      if(message.beginParse().preloadUint(2)!==2) throw Error('external messages only');
      const result = await chain.sendMessage(message);
      return {transactions:result.transactions.length};
    }
    default: throw Error('Unknown method');
    }
  }
  http.createServer(async (req,res)=>{
    let id=null;
    res.setHeader('content-type','application/json');
    try {
      const parts=[];for await(const part of req)parts.push(part);
      const call=JSON.parse(Buffer.concat(parts));id=call.id;
      const result=await dispatch(call.method,call.params);
      res.end(JSON.stringify({jsonrpc:'2.0',id,result}));
    } catch {res.end(JSON.stringify({jsonrpc:'2.0',id,error:{code:-32602,message:'Invalid TON request'}}));}
  }).listen(Number(process.argv[2]),'127.0.0.1');
}
start().catch(error=>{console.error(error);process.exitCode=1;});
