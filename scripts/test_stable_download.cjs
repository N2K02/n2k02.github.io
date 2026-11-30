'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('assets/js/stable-download.js', 'utf8');

async function check(response) {
  const elements = Object.fromEntries(['version', 'details', 'download', 'notes'].map(id => [id, {
    textContent: '', href: '', removeAttribute() {},
  }]));
  let requested;
  const context = {
    document: {currentScript: {dataset: {repo: 'N2K02/BCam'}}, getElementById: id => elements[id]},
    fetch: async url => { requested = url; return response; },
  };
  vm.runInNewContext(source, context);
  await new Promise(resolve => setImmediate(resolve));
  return {elements, requested};
}
(async () => {
  const asset = {name: 'BCam-5.9.apk', size: 1200000, browser_download_url: 'https://github.com/N2K02/BCam/releases/download/v5.9/BCam-5.9.apk'};
  const valid = await check({ok:true, json:async () => ({tag_name:'v5.9', draft:false, prerelease:false, assets:[asset]})});
  assert.equal(valid.requested, 'https://api.github.com/repos/N2K02/BCam/releases/latest');
  assert.equal(valid.elements.download.href, asset.browser_download_url);
  for (const release of [
    {tag_name:'v6.0', prerelease:true, assets:[asset]},
    {tag_name:'v6.0', draft:true, assets:[asset]},
    {tag_name:'v6.0', assets:[{...asset, browser_download_url:'https://example.com/BCam.apk'}]},
    {tag_name:'v6.0', assets:[]},
  ]) {
    const result = await check({ok:true, json:async () => release});
    assert.equal(result.elements.download.href, 'https://github.com/N2K02/BCam/releases/latest');
    assert.equal(result.elements.download.textContent, 'View latest stable release');
  }
  const offline = await check({ok:false});
  assert.equal(offline.elements.download.href, 'https://github.com/N2K02/BCam/releases/latest');
  console.log('Stable download behavior passed: stable APK, prerelease/draft rejection, invalid assets, and offline fallback.');
})().catch(error => { console.error(error); process.exitCode = 1; });

(async () => {
  const resolver = fs.readFileSync('assets/js/vrec-download.js', 'utf8');
  const stable = JSON.parse(fs.readFileSync('vrec/updates/main.json', 'utf8'));
  // The unmarked case must not depend on which release Pages just synchronized.
  delete stable.backends;
  const ids = ['version', 'details', 'download', 'note'];
  const latest = 'https://github.com/N2K02/VREC/releases/latest';
  async function run(manifest, ok = true) {
    const elements = Object.fromEntries(ids.map(id => [id, {href: id === 'download' ? latest : '', textContent: ''}]));
    vm.runInNewContext(resolver, {
      document: {getElementById: id => elements[id]},
      fetch: async url => {
        assert.equal(url, '/vrec/updates/main.json');
        return {ok, json: async () => manifest};
      },
    });
    await new Promise(resolve => setImmediate(resolve));
    return elements;
  }
  const result = await run(stable);
  assert.equal(result.download.href, stable.apkUrl);
  assert.match(result.download.textContent, /Download APK/);
  assert.equal(result.note.textContent, '');
  const unified = await run({...stable, backends: ['adb', 'shizuku']});
  assert.match(unified.note.textContent, /One APK includes ADB and Shizuku/);
  for (const invalid of [
    null, {...stable, tag: 'adb-v8.7'}, {...stable, sha256: null}, {...stable, versionCode: 0},
    {...stable, apkUrl: stable.apkUrl + '?x=1'}, {...stable, channel: 'experimental'},
  ]) assert.equal((await run(invalid)).download.href, latest);
  assert.equal((await run(null, false)).download.href, latest);
  for (const path of ['vrec/index.html', 'vrec/download/index.html']) {
    const html = fs.readFileSync(path, 'utf8');
    assert.doesNotMatch(html, /id="download-(adb|shizuku|experimental)/);
    assert.doesNotMatch(html, /architecture-downloads\.js/);
  }
  console.log('VREC downloads one canonical main APK; variants and experimental APKs are excluded.');
})().catch(error => { console.error(error); process.exitCode = 1; });
