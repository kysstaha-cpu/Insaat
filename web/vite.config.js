import path from 'node:path';
import { defineConfig } from 'vite';

const aktarim = path.resolve(import.meta.dirname, '../aktarim');

// aktarim klasörüne yeni ya da değişmiş bir GLB gelince sayfaya haber verir.
function modelIzleyici() {
  return {
    name: 'model-izleyici',
    configureServer(server) {
      let bekleyen;
      const haberVer = (dosya) => {
        const yol = path.resolve(dosya);
        if (path.dirname(yol) !== aktarim || !yol.endsWith('.glb')) return;
        clearTimeout(bekleyen);
        // Dosyanın yazımı bitsin diye kısa bir bekleme.
        bekleyen = setTimeout(() => server.ws.send('model-degisti', { ad: path.basename(yol) }), 300);
      };
      server.watcher.add(aktarim);
      server.watcher.on('add', haberVer);
      server.watcher.on('change', haberVer);
    },
  };
}

// aktarim klasöründeki GLB dosyaları doğrudan sayfadan açılabilsin diye
// "public" klasörü olarak o klasör kullanılıyor.
export default defineConfig({
  publicDir: aktarim,
  plugins: [modelIzleyici()],
  server: { host: 'localhost', port: 5173, strictPort: true },
});
