/* VREC's public download is independent of the legacy in-app update feeds. */
(() => {
  'use strict';
  const link = document.getElementById('download');
  const version = document.getElementById('version');
  const details = document.getElementById('details');
  const note = document.getElementById('note');
  if (!link || !version || !details) return;
  fetch('/vrec/updates/main.json', {cache: 'no-store'})
    .then(response => {
      if (!response.ok) throw Error('VREC release unavailable');
      return response.json();
    })
    .then(manifest => {
      const tag = manifest && /^v([0-9]+\.[0-9]+)$/.exec(manifest.tag);
      if (!tag || manifest.channel !== 'stable' ||
          !Number.isSafeInteger(manifest.versionCode) || manifest.versionCode <= 0 ||
          !Number.isSafeInteger(manifest.apkSize) || manifest.apkSize <= 0 ||
          typeof manifest.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(manifest.sha256))
        throw Error('Invalid VREC metadata');
      const name = 'VREC-' + tag[1] + '.apk';
      const url = 'https://github.com/N2K02/VREC/releases/download/' + tag[0] + '/' + name;
      if (manifest.apkName !== name || manifest.apkUrl !== url) throw Error('Not the main APK');
      link.href = url;
      link.textContent = '↓ Download APK';
      version.textContent = 'VREC ' + tag[1];
      details.textContent = 'Stable APK · ' + (manifest.apkSize / 1048576).toFixed(1) + ' MB';
      if (note && Array.isArray(manifest.backends) && manifest.backends.join(',') === 'adb,shizuku')
        note.textContent = 'One APK includes ADB and Shizuku. Choose a connection after installing.';
    })
    .catch(() => {
      details.textContent = 'Direct APK lookup unavailable. Open the official latest stable release.';
    });
})();
