# A-LINK USA Web Sitesi

**Canlı site:** https://a-linkusa.com

A-LINK USA'nın tanıtım sitesi: Translation, Recruitment ve HR Consulting hizmetleri, İngilizce ve Türkçe. Statik site GitHub Pages'te yayınlanıyor. "Submit Request" formunun backend'i AWS'te (us-east-1) çalışıyor.

Mimari diyagramlar, sözlük ve servis rolleri için: [docs/architecture.md](docs/architecture.md)

---

## Proje yapısı

```
a-link-website/
├── index.html / index-tr.html               Ana sayfa (EN / TR)
├── translation.html / translation-tr.html    Translation hizmeti
├── recruitment.html / recruitment-tr.html    Recruitment hizmeti
├── consulting.html / consulting-tr.html      HR Consulting hizmeti
├── form-test.html                            Form test sayfası (menüde yok, noindex)
├── assets/                                   CSS, JS, Sass, Font Awesome (HTML5 UP "Phantom" teması)
├── images/                                   Logo, favicon, hizmet görselleri
├── backend/
│   ├── lambda_function.py                    Form backend'i (AWS Lambda, Python 3.13)
│   └── iam-policy.json                       Lambda rolünün izin politikası
├── docs/
│   └── architecture.md                       Mimari, sözlük, roller
├── CNAME                                     Özel domain: a-linkusa.com
├── README.txt                                Temanın orijinal açıklaması (HTML5 UP)
└── LICENSE.txt                               Tema lisansı (CCA 3.0)
```

## Mimari (özet)

```
Ziyaretçi ──► Squarespace DNS ──► GitHub Pages (statik HTML/CSS/JS)
    │
    └── form POST ──► API Gateway (HTTP API, POST /requests)
                          └──► Lambda (Python 3.13)
                                 ├── 1. DynamoDB'ye kaydet
                                 ├── 2. SNS → Gmail bildirimi
                                 └── 3. Salesforce Lead (opsiyonel, SF_ENABLED=true)
```

Ayrıntılar ve hedef mimari (S3 + CloudFront): [docs/architecture.md](docs/architecture.md)

## Lokal çalıştırma

Build adımı yok, saf statik site. Proje klasöründe:

```bash
python3 -m http.server 8000
# http://localhost:8000
```

Form lokalde de gerçek API'ye gönderir, yani test gönderimleri DynamoDB'ye düşer ve bildirim maili gelir. API Gateway CORS ayarında `http://localhost:8000` izinli değilse tarayıcı isteği engeller.

## Deploy

**Site:** `main` branch'ine push → GitHub Pages otomatik yayınlar (`CNAME` dosyası domain'i bağlar).

```bash
git add .
git commit -m "..."
git push origin main
```

**Backend:** Lambda kodu şimdilik elle güncelleniyor:

1. AWS Console → Lambda → fonksiyon → Code sekmesi
2. `backend/lambda_function.py` içeriğini yapıştır → **Deploy**
3. `form-test.html` ile test et, sonra CloudWatch Logs'a bak

## Form backend'i

|          |                                                                        |
| -------- | ---------------------------------------------------------------------- |
| Endpoint | `POST https://fhge9hr4c6.execute-api.us-east-1.amazonaws.com/requests` |
| Runtime  | Python 3.15, sadece standart kütüphane + boto3                         |
| Region   | us-east-1                                                              |
| Kayıt    | DynamoDB, her talep önce buraya yazılır                                |
| Bildirim | SNS topic `alink-new-request` → Gmail                                  |
| CRM      | Salesforce Lead (Client Credentials OAuth), opsiyonel                  |

**İstek gövdesi (JSON):**

| Alan       | Zorunlu | Kural                                                  |
| ---------- | ------- | ------------------------------------------------------ |
| `name`     | evet    | 1–100 karakter                                         |
| `email`    | evet    | geçerli e-posta, en fazla 200                          |
| `service`  | evet    | `Translation`, `Recruitment`, `HR Consulting`, `Other` |
| `message`  | evet    | 1–3000 karakter                                        |
| `phone`    | hayır   | en fazla 40                                            |
| `company`  | hayır   | en fazla 150                                           |
| `language` | hayır   | sayfanın dili (`en` / `tr`)                            |
| `page`     | hayır   | gönderildiği sayfa yolu                                |
| `website`  | —       | honeypot; doluysa istek sessizce yok sayılır           |

**Lambda environment variables:**

| Değişken     | Değer                                      |
| ------------ | ------------------------------------------ |
| `TABLE_NAME` | DynamoDB tablo adı                         |
| `SF_ENABLED` | `false` / `true` (Salesforce entegrasyonu) |

**SSM Parameter Store** (sadece `SF_ENABLED=true` iken):

| Parametre                 | Tip                          |
| ------------------------- | ---------------------------- |
| `/alink/sf/domain`        | String (org My Domain URL'i) |
| `/alink/sf/client_id`     | SecureString                 |
| `/alink/sf/client_secret` | SecureString                 |

Gizli bilgiler repoda tutulmaz, sadece SSM'de durur.

## Sorun giderme

- **Form "Something went wrong" diyor:** CloudWatch Logs → Lambda'nın log grubu.
- **CORS hatası (tarayıcı konsolunda):** API Gateway → CORS → izinli origin'lere `https://a-linkusa.com` ekli mi?
- **Salesforce Lead oluşmadı:** DynamoDB kaydında `sf_status` ve `sf_error` alanlarına bak. Kayıt her durumda saklanır, kullanıcıya hata dönmez.
- **Bildirim maili gelmiyor:** SNS subscription'ı onaylandı mı (Confirmed)?

## Yol haritası

- [ ] Siteyi GitHub Pages'ten S3 + CloudFront'a taşı (ACM ile SSL, Route 53 DNS)
- [ ] GitHub Actions + OIDC ile otomatik deploy (site ve Lambda)
- [ ] Salesforce entegrasyonunu aç (`SF_ENABLED=true`)
- [ ] Belki ileride siteyi TypeScript veya Python ile yeniden yaz

## Krediler

Tema: [Phantom by HTML5 UP](https://html5up.net), CCA 3.0 lisansı (`LICENSE.txt`, `README.txt`). İkonlar: Font Awesome.
