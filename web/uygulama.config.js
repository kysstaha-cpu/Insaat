// Çift tıkla açılan uygulamanın 3D bölümünü hazırlar: uygulama/goruntuleyici.js ve uygulama/modeller.js
// Kullanım (web klasöründe): node node_modules/vite/bin/vite.js build --config uygulama.config.js
import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { defineConfig } from 'vite';

const kok = path.resolve(import.meta.dirname, '..');
const hedef = path.join(kok, 'uygulama');

// Sayfa sunucusuz (file://) açılınca tarayıcı GLB dosyasını okutmaz; bu yüzden modeller betiğin içine gömülür.
function modelleriGom() {
  return {
    name: 'modelleri-gom',
    closeBundle() {
      const klasor = path.join(kok, 'aktarim');
      const modeller = {};
      for (const ad of readdirSync(klasor).filter((x) => x.endsWith('.glb'))) {
        modeller[ad] = readFileSync(path.join(klasor, ad)).toString('base64');
      }
      mkdirSync(hedef, { recursive: true });
      writeFileSync(path.join(hedef, 'modeller.js'), `window.MODELLER = ${JSON.stringify(modeller)};\n`);
    },
  };
}

export default defineConfig({
  publicDir: false,
  plugins: [modelleriGom()],
  build: {
    outDir: hedef,
    emptyOutDir: false,
    chunkSizeWarningLimit: 2000,
    lib: { entry: path.join(import.meta.dirname, 'src/main.js'), name: 'Goruntuleyici', formats: ['iife'], fileName: () => 'goruntuleyici.js' },
  },
});
