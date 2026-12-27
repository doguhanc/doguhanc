# Kurulum (bir kez)
1. github.com'da hesap aç, "New repository" ile **Public** bir depo oluştur.
2. ZIP'i aç. "uploading an existing file" bağlantısıyla klasörün İÇİNDEKİLERİ sürükleyip bırak, "Commit changes" de.
3. `.github` klasörü gizli olduğu için yüklenmeyebilir. Depoda yoksa: "Add file → Create new file",
   ad olarak `.github/workflows/reels.yml` yaz, reels.yml içeriğini yapıştır, kaydet.
4. Settings → Pages → Source: **GitHub Actions**.
5. Actions → "Satranc Reels" → **Run workflow**. İlk çalışma birkaç dakika sürer.
6. Panel adresi: `https://KULLANICI_ADIN.github.io/DEPO_ADI/`

Durdurmak: Actions → Satranc Reels → ⋯ → **Disable workflow**. Devam: **Enable workflow**.
Hata olursa Actions sekmesinde kırmızı çalışmayı açıp mesajı kopyala.
