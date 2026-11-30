/* Select VREC's single verified stable APK only after the source release cutover. */
(() => {
  'use strict';
  const project = 'https://github.com/N2K02/VREC';
  const unified = document.getElementById('unified-download');
  const legacy = document.getElementById('legacy-downloads');
  const status = document.getElementById('vrec-release-status');
  if (!unified || !legacy || !status) return;

  function isVerifiedManifest(manifest) {
    return manifest && manifest.channel === 'stable' &&
      Number.isSafeInteger(manifest.versionCode) && manifest.versionCode > 0 &&
      manifest.versionCode <= 2100000000 &&
      Number.isSafeInteger(manifest.apkSize) && manifest.apkSize > 0 &&
      typeof manifest.sha256 === 'string' && /^[0-9a-f]{64}$/.test(manifest.sha256) &&
      typeof manifest.tag === 'string';
  }
  function matches(manifest, tagPattern, filename) {
    const match = tagPattern.exec(manifest.tag);
    if (!match) return false;
    const name = filename(match[1]);
    return manifest.apkName === name &&
      manifest.apkUrl === project + '/releases/download/' + manifest.tag + '/' + name;
  }
  function loadLegacy() {
    const script = document.createElement('script');
    script.src = '/assets/js/architecture-downloads.js?v=5';
    script.dataset.repo = 'N2K02/VREC';
    script.dataset.catalog = '/vrec/download/apks.json';
    script.addEventListener('error', () => {
      const fallback = document.getElementById('download-status');
      if (fallback) fallback.textContent = 'Could not load the download list. Use GitHub Releases below.';
    });
    document.body.appendChild(script);
  }

  fetch('/vrec/updates/stable.json', {cache: 'no-store'})
    .then(response => {
      if (!response.ok) throw Error('VREC release unavailable');
      return response.json();
    })
    .then(manifest => {
      if (!isVerifiedManifest(manifest)) throw Error('No verified download');
      const marked = Array.isArray(manifest.backends) &&
        manifest.backends.length === 2 && manifest.backends[0] === 'adb' && manifest.backends[1] === 'shizuku';
      if (marked && matches(manifest, /^v([0-9]+\.[0-9]+)$/, version => 'VREC-' + version + '.apk')) {
        const version = document.getElementById('version');
        const details = document.getElementById('details');
        const link = document.getElementById('download');
        if (version && details && link) {
          version.textContent = 'VREC ' + manifest.tag.slice(1);
          details.textContent = 'Stable APK · ' + (manifest.apkSize / 1048576).toFixed(1) + ' MB';
          link.href = manifest.apkUrl;
        }
        unified.hidden = false;
      } else if (!('backends' in manifest) &&
          matches(manifest, /^adb-v([0-9]+\.[0-9]+)$/, version => 'VREC-ADB-' + version + '.apk')) {
        legacy.hidden = false;
        loadLegacy();
      } else {
        throw Error('No recognized verified VREC download');
      }
      status.hidden = true;
    })
    .catch(() => {
      status.textContent = 'Could not verify the current VREC downloads. Reload the page to try again.';
      const fallback = document.getElementById('vrec-release-fallback');
      if (fallback) fallback.hidden = false;
    });
})();
