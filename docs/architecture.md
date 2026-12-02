# A-Link USA Mimari

> Statik site GitHub Pages'te, form backend'i AWS'te (us-east-1).

Bu doküman Claude'daki **"A-Link USA Mimari Diyagramı"** whiteboard'unun repo içindeki kopyasıdır:
https://claude.ai/artifact/MH5gRBAcaUCAWbiXDhLnLA

Diyagramlar Mermaid formatında; GitHub'da ve VS Code'da (Mermaid eklentisiyle) otomatik çizilir.

---

## 1. Mevcut mimari

```mermaid
flowchart LR
    V([Ziyaretçi])
    DNS[Squarespace DNS<br/>a-linkusa.com]
    GP[GitHub Pages<br/>statik HTML / CSS / JS]
    SF[Salesforce<br/>Lead, opsiyonel]
    GM[Gmail<br/>bildirim adresi]

    subgraph AWS["AWS hesabı · us-east-1"]
        APIGW[API Gateway<br/>HTTP API<br/>POST /requests]
        L[Lambda<br/>Python 3.13]
        DDB[(DynamoDB<br/>alink-requests)]
        SNS[[SNS topic<br/>alink-new-request]]
        SSM[SSM Parameter Store<br/>Salesforce kimlik bilgileri]
        CW[CloudWatch Logs<br/>Lambda logları]
    end

    V -- a-linkusa.com --> DNS
    DNS -- yönlendirir --> GP
    V -- form POST --> APIGW
    APIGW --> L
    L -- 1. kaydet --> DDB
    L -- 2. bildir --> SNS
    SNS -- e-posta --> GM
    L -. 3. Lead .-> SF
    L -. okur .-> SSM
    L -.-> CW
```

**Akış**
1. Ziyaretçi `a-linkusa.com`'a girer; Squarespace DNS onu GitHub Pages'e yönlendirir.
2. Form gönderilince tarayıcı API Gateway'e `POST /requests` atar.
3. Lambda veriyi doğrular ve **önce DynamoDB'ye kaydeder**, böylece hiçbir talep kaybolmaz.
4. SNS üzerinden Gmail'e bildirim maili gider.
5. `SF_ENABLED=true` ise Salesforce'ta Lead oluşturulur. Hata olursa DynamoDB kaydına `sf_status=error` yazılır, kullanıcıya hata dönmez.

---

## 2. Hedef mimari: site de AWS'te

> S3 + CloudFront, GitHub Actions ile otomatik deploy

```mermaid
flowchart LR
    V([Ziyaretçi])
    REPO[GitHub repo<br/>main branch]
    GHA[GitHub Actions<br/>push → deploy]

    subgraph AWS["AWS hesabı · us-east-1"]
        R53[Route 53<br/>DNS, domain kaydı Squarespace'te kalır]
        CF[CloudFront<br/>CDN + HTTPS]
        S3[(S3 bucket<br/>site dosyaları, private)]
        FB[Form backend<br/>API Gateway → Lambda → DynamoDB + SNS<br/>yukarıdakiyle aynı, değişmez]
        IAM[IAM rolü<br/>GitHub OIDC]
    end

    V -- a-linkusa.com --> R53
    R53 -- alias --> CF
    CF -- OAC ile okur --> S3
    V -- form POST --> FB
    REPO -- push --> GHA
    GHA -- OIDC --> IAM
    IAM -- s3 sync --> S3
```

---
