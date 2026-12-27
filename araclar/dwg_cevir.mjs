// DWG çizimini okunabilir DXF'e çevirir (AutoCAD 2020'nin konsol aracıyla).
//   node araclar/dwg_cevir.mjs cizimler/plan.dwg [cikti.dxf]
// Asıl DWG'ye dokunmaz, geçici bir kopya üzerinde çalışır.
import { spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const KONSOL = 'C:\\Program Files\\Autodesk\\AutoCAD 2020\\accoreconsole.exe';
const [girdi, istenen] = process.argv.slice(2);
if (!girdi || !existsSync(girdi)) {
  console.error('DWG dosyası bulunamadı:', girdi);
  process.exit(1);
}
const cikti = path.resolve(istenen ?? girdi.replace(/\.dwg$/i, '.dxf'));

const gecici = mkdtempSync(path.join(tmpdir(), 'dwg-'));
try {
  const dwg = path.join(gecici, 'c.dwg');
  const dxf = path.join(gecici, 'c.dxf');
  const betik = path.join(gecici, 'c.scr');
  copyFileSync(girdi, dwg);
  writeFileSync(betik, `_DXFOUT\r\n"${dxf}"\r\n\r\n_QUIT\r\n_Y\r\n`, 'latin1');

  const basla = Date.now();
  const s = spawnSync(KONSOL, ['/i', dwg, '/s', betik, '/l', 'en-US'], {
    input: '',
    timeout: 50_000,
    windowsHide: true,
  });
  const tamam = existsSync(dxf) && readFileSync(dxf, 'latin1').trimEnd().endsWith('EOF');
  if (!tamam) {
    console.error('Çevrilemedi.', s.error?.message ?? '');
    console.error((s.stdout ?? Buffer.alloc(0)).toString('utf16le').slice(-1500));
    process.exitCode = 1;
  } else {
    copyFileSync(dxf, cikti);
    console.log(`${cikti} yazıldı (${((Date.now() - basla) / 1000).toFixed(1)} sn)`);
  }
} finally {
  rmSync(gecici, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
}
