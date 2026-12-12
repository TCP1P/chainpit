const fs = require('node:fs');
const load = process.env.CHAINPIT_TON
  ? require('node:module').createRequire(process.env.CHAINPIT_TON)
  : require;
const { runTolkCompiler } = load('@ton/tolk-js');

async function build() {
  const result = await runTolkCompiler({
    entrypointFileName: 'contracts/Challenge.tolk',
    fsReadCallback: path => fs.readFileSync(path, 'utf8')
  });
  if (result.status === 'error') throw new Error(result.message);
  fs.mkdirSync('build', {recursive: true});
  fs.writeFileSync('build/Challenge.boc', Buffer.from(result.codeBoc64, 'base64'));
}

build().catch(error => { console.error(error.message); process.exitCode = 1; });
