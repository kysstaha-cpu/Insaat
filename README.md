# 150 m² cami

2D mimari çizimden hazırlanmış 3D cami modeli, render görüntüleri ve sürükleyerek dönen akşam görünümü.

![Caminin akşam görünümü](render/cami_aksam.png)

## Nasıl açılır

1. Bu sayfada yeşil **Code** düğmesine, sonra **Download ZIP** seçeneğine bas.
2. İnen dosyaya sağ tıkla, **Tümünü ayıkla** de.
3. Klasördeki **Uygulamayi Ac.bat** dosyasına çift tıkla. Windows uyarı verirse `index.html` dosyasına çift tıklamak da aynı uygulamayı açar.

Kurulum gerekmez. Uygulamada üç bölüm var:

- **Akşam turu:** Camiyi sürükleyerek döndür, tekerlekle veya iki parmakla yaklaş.
- **3D model:** Modeli her yönden incele. Parçalar ve ölçüler listesi sol üstte.
- **Görüntüler:** Akşam, gündüz ve yukarıdan render'lar.

Yapının ölçüleri çizimden alındı. Palmiyeler, su birikintileri, gökyüzü ve dış aydınlatma temsilidir.

## Klasörler

| Klasör | İçinde ne var |
| --- | --- |
| `sahneler/` | Blender dosyaları |
| `aktarim/` | 3D modeller (GLB) |
| `render/` | Render görüntüleri |
| `tur/` | Sürükleyerek dönen akşam görünümü |
| `uygulama/` | Uygulamanın 3D model bölümü |
| `araclar/` | Modeli ve render'ları üreten Blender betikleri |
| `web/` | 3D görüntüleyicinin kaynak kodu (three.js) |
