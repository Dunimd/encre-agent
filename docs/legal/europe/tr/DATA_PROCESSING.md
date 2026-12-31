# Veri İşleme (Türkiye)

**Son Güncelleme:** 29 Aralık 2026
**Sürüm:** 0.5.1
**Kapsam:** Dunimd hizmetlerinin Türkiye'deki kullanıcılar bakımından veri işleme faaliyetleri
**Dil:** Türkiye'deki kullanıcılar bakımından bu Türkçe metin esastır. Çevirilerle çelişki hâlinde Türkçe metin geçerlidir. Türkiye Cumhuriyeti mevzuatının emredici hükümleri saklıdır.

> **Türkiye belgeleri:**
> [Gizlilik Politikası](PRIVACY.md) · [Hizmet Şartları](TERMS.md) · [Kullanıcı Sözleşmesi](USER_AGREEMENT.md) · [Çocukların Gizliliği](MINORS_PRIVACY.md) · [İçerik Kuralları](CONTENT_GUIDELINES.md) · [Veri İşleme](DATA_PROCESSING.md)

---

## İçindekiler

1. [Kapsam, roller ve Gizlilik Politikası ile ilişki](#1-kapsam-roller-ve-gizlilik-politikası-ile-ilişki)
2. [Mimari ve veri akışları](#2-mimari-ve-veri-akışları)
3. [Veri kategorileri ve amaçlar](#3-veri-kategorileri-ve-amaçlar)
4. [Hizmet bazında işleme](#4-hizmet-bazında-işleme)
5. [Telemetri, tanılama ve rıza](#5-telemetri-tanılama-ve-rıza)
6. [Veri işleyenler ve üçüncü taraflar](#6-veri-işleyenler-ve-üçüncü-taraflar)
7. [Yurt dışına aktarım](#7-yurt-dışına-aktarım)
8. [Güvenlik tedbirleri](#8-güvenlik-tedbirleri)
9. [Saklama ve silme](#9-saklama-ve-silme)
10. [İlgili kişi talepleri](#10-i̇lgili-kişi-talepleri)
11. [Değişiklikler ve iletişim](#11-değişiklikler-ve-iletişim)

---

## 1. Kapsam, roller ve Gizlilik Politikası ile ilişki

1.1 Bu belge, Dunimd'in kişisel verileri **nasıl** işlediğini teknik olarak açıklar. Haklarınızı ve amaçları anlatan [Gizlilik Politikası](PRIVACY.md) belgesini tamamlar.

1.2 **Roller.** Hesap tabanlı ve barındırılan hizmetlerde Dunimd **veri sorumlusudur**. Kurumsal müşteriler söz konusu olduğunda Dunimd **veri işleyen** olarak hareket edebilir; bu durumda ayrı bir **veri işleme sözleşmesi (DPA)** uygulanır.

1.3 **Yerel öncelik.** Encre Agent'ta veriler kural olarak **cihazda** işlenir. Bir bulut özelliğini açmadıkça veya üçüncü taraf bir sağlayıcı yapılandırmadıkça Dunimd istem, yanıt veya sohbet geçmişini almaz.

1.4 Dayanak mevzuat **6698 sayılı KVKK** ve ilgili ikincil mevzuattır.

## 2. Mimari ve veri akışları

| Mod | Veri akışı | Alıcı |
|---|---|---|
| **Yerel mod** | Yalnızca cihazda işleme | Dunimd'e aktarım yok |
| **Bulut özellikleri** | Kullanıcı özelliği açıkça etkinleştirir | Dunimd (veri sorumlusu) |
| **Kullanıcı yapılandırmalı sağlayıcılar** | Doğrudan cihazdan aktarım | Seçilen üçüncü taraf |
| **Barındırılan çıkarım (PiscesLx)** | Dunimd'e istek | Dunimd; yalnızca meta veriler |
| **Telemetri** | Yalnızca rızayla | Dunimd |

2.2 **Aktarım** **TLS 1.2 veya üstü** ile yapılır. **API anahtarları** **AES-256-GCM** ile şifrelenerek saklanır.

## 3. Veri kategorileri ve amaçlar

| Veri kategorisi | Örnekler | Amaç | Hukuki sebep |
|---|---|---|---|
| Yerel veriler | Ajan tanımları, istemler, yanıtlar, geçmiş, bellek, ayarlar | Hizmetin sunulması | Sözleşmenin ifası (yerel) |
| Hesap ve faturalama | E-posta, hesap kimliği, fatura bilgileri | Sözleşme, faturalama | Sözleşmenin ifası; kanuni yükümlülük |
| Destek verileri | Talep, ekler | Destek | Sözleşme / meşru menfaat |
| Telemetri | Teknik kullanım ve hata verileri | İyileştirme, kararlılık | Açık rıza |
| Çıkarım meta verileri | Zaman damgası, model kimliği, token, gecikme, hata kodu | Faturalama, güvenlik | Sözleşmenin ifası |
| Güvenlik verileri | Denetim ve erişim kayıtları | Güvenlik | Meşru menfaat; kanuni yükümlülük |

3.2 Olağan kullanımda **özel nitelikli kişisel veri** işlenmez. **Kişisel veri satılmaz.** Açık rıza olmaksızın kullanıcı içerikleriyle **model eğitilmez**.

## 4. Hizmet bazında işleme

| Hizmet | İşleme | Özellikler |
|---|---|---|
| **Encre Agent** | Yerel öncelikli; 28 sohbet platformu entegrasyonu, 53 LLM sağlayıcısı, 256 eklenti paketi | Veriler cihazda kalır; bulut isteğe bağlı |
| **PiscesLx** | LLM barındırma, ince ayar, barındırılan çıkarım | Yalnızca meta veriler; istem/yanıtlar varsayılan olarak saklanmaz |
| **Dunimd Enterprise** | Kurumsal işlevler, yönetim | DPA mümkün |
| **StadionOS** | İşletim sistemi projesi | Ayrı lisans; yerel işleme |
| **Dunimd Cloud** | Barındırılan hizmetler | Veri sorumlusu; TLS, AES-256-GCM |
| **Dunimd Studio** | Oluşturma ve yönetim araçları | Hesap tabanlı |
| **Dunimd Support** | Destek talepleri | Talep işleme amacıyla |

## 5. Telemetri, tanılama ve rıza

5.1 **Telemetri varsayılan olarak kapalıdır** ve yalnızca **açık rıza** ile toplanır. Rızayı her zaman geleceğe etkili olarak geri alabilirsiniz.

5.2 **Klavye girişleri**, **ekran görüntüsü**, **pano içeriği** veya **tam sohbet geçmişi** toplanmaz.

5.3 Telemetri verileri yalnızca **kararlılık, hata analizi ve iyileştirme** için kullanılır; reklam amacıyla kullanılmaz.

## 6. Veri işleyenler ve üçüncü taraflar

6.1 **Veri işleyen kategorileri:** barındırma, faturalama, destek, güvenlik ve iletişim. Bunlar özenle seçilir, gizlilik altındadır ve talimatlarımız doğrultusunda hareket eder.

6.2 **Kullanıcı yapılandırmalı sağlayıcılar** içeriği **doğrudan cihazdan** alır; Dunimd aracı değildir.

6.3 **Kurumsal müşteriler** **DPA** akdedebilir.

6.4 **Veri işleyen listesi** talep üzerine dunimd@outlook.com adresinden sağlanır.

## 7. Yurt dışına aktarım

7.1 **Yerel modda** aktarım yapılmaz.

7.2 **Kullanıcı yapılandırmalı sağlayıcılarda** aktarım doğrudan cihazdan yapılır.

7.3 Kendi aktarımlarımız KVKK'nın 9. maddesi uyarınca **yeterlilik kararına**, **uygun güvencelere (yazılı taahhütname veya standart sözleşme)** veya kanuni hâllere dayanır.

## 8. Güvenlik tedbirleri

8.1 **Aktarım:** TLS 1.2 veya üstü. **Saklama:** API anahtarları için AES-256-GCM.

8.2 **Erişim:** en az yetki ilkesi, rol tabanlı yetkiler, **denetim kaydı**.

8.3 **Organizasyon:** düzenli kontroller, eğitimler ve olay yönetimi.

8.4 **İhlal bildirimi.** İhlali **en kısa sürede ve her hâlükârda 72 saat içinde** KVKK Kurumu'na ve etkilenen kişilere bildiririz.

8.5 **Güvenlik açıkları:** [docs/SECURITY.md](../../../SECURITY.md).

## 9. Saklama ve silme

| Veri kategorisi | Saklama | Silme |
|---|---|---|
| Yerel veriler | Siz silene kadar | Cihazda sizin tarafınızdan |
| Hesap verileri | Sözleşme süresi | Kanuni yükümlülükler sonrasında |
| Faturalama verileri | Kanuni saklama süreleri | Süre sonunda |
| Destek verileri | Sonuçlanıncaya kadar | Makul süreyle sınırlı |
| Telemetri | Amaca uygun süre | Amaç sona erince |
| Çıkarım meta verileri | 90 gün | Süre sonunda |

9.2 **Yedekler** belirli bir döngüde üzerine yazılır ve aktif olarak kullanılmaz.

## 10. İlgili kişi talepleri

10.1 Haklar ve usuller [Gizlilik Politikası](PRIVACY.md) belgesinde açıklanmıştır (bilgi alma, düzeltme, silme, itiraz, zararın giderilmesi).

10.2 **Talepler** **dunimd@outlook.com** (Konu: „Privacy") adresine iletilir. En geç **30 gün** içinde yanıtlanır.

10.3 **KVKK Kurumu**'na şikâyet yolu açıktır.

## 11. Değişiklikler ve iletişim

11.1 Önemli değişiklikleri, kanunen izin verildiği ölçüde **en az 30 gün** önceden bildiririz; emredici haklar saklıdır.

11.2 **İletişim:** dunimd@outlook.com · https://dunimd.com.

---

*Bu belge, Türkiye'ye ilişkin Dunimd belgelerinin bir parçasıdır ve [Gizlilik Politikası](PRIVACY.md) ile [Hizmet Şartları](TERMS.md) ile birlikte okunur. Hukuki danışmanlık teşkil etmez. Emredici Türk mevzuatı önceliklidir.*
