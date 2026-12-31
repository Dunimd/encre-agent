# Hizmet Şartları (Türkiye)

**Son Güncelleme:** 29 Aralık 2026
**Sürüm:** 0.5.1
**Kapsam:** Dunimd hizmetlerinin Türkiye'deki kullanıcılar için sunulması
**Dil:** Türkiye'deki kullanıcılar bakımından bu Türkçe metin esastır. Çevirilerle çelişki hâlinde Türkçe metin geçerlidir. Türkiye Cumhuriyeti mevzuatının emredici hükümleri saklıdır.

> **Türkiye belgeleri:**
> [Gizlilik Politikası](PRIVACY.md) · [Hizmet Şartları](TERMS.md) · [Kullanıcı Sözleşmesi](USER_AGREEMENT.md) · [Çocukların Gizliliği](MINORS_PRIVACY.md) · [İçerik Kuralları](CONTENT_GUIDELINES.md) · [Veri İşleme](DATA_PROCESSING.md)

---

## İçindekiler

1. [Kabul, kapsam ve ehliyet](#1-kabul-kapsam-ve-ehliyet)
2. [Hizmetler](#2-hizmetler)
3. [Hesaplar ve güvenlik](#3-hesaplar-ve-güvenlik)
4. [Yazılım lisansı ve açık kaynak bileşenler](#4-yazılım-lisansı-ve-açık-kaynak-bileşenler)
5. [Kabul edilebilir kullanım ve içerik](#5-kabul-edilebilir-kullanım-ve-içerik)
6. [Yapay zekâ çıktıları, fikri mülkiyet ve kullanıcı içerikleri](#6-yapay-zekâ-çıktıları-fikri-mülkiyet-ve-kullanıcı-içerikleri)
7. [Üçüncü taraf hizmetler ve entegrasyonlar](#7-üçüncü-taraf-hizmetler-ve-entegrasyonlar)
8. [Ücretli hizmetler, faturalama ve tüketici hakları](#8-ücretli-hizmetler-faturalama-ve-tüketici-hakları)
9. [Sorumluluk sınırlamaları](#9-sorumluluk-sınırlamaları)
10. [Tazminat](#10-tazminat)
11. [Askıya alma ve sona erme](#11-askıya-alma-ve-sona-erme)
12. [Bu Şartlarda değişiklik](#12-bu-şartlarda-değişiklik)
13. [Uygulanacak hukuk, uyuşmazlıklar ve iletişim](#13-uygulanacak-hukuk-uyuşmazlıklar-ve-iletişim)

---

## 1. Kabul, kapsam ve ehliyet

1.1 Bu Hizmet Şartları („Şartlar"), **Dunimd** ile siz arasında **Encre Agent** ve diğer Dunimd hizmetlerinin kullanımına ilişkin esasları düzenler.

1.2 Şartları **„Kabul Et" düğmesine basarak**, yazılımı indirerek veya Hizmetleri fiilen kullanarak kabul etmiş sayılırsınız. Kabul etmiyorsanız Hizmetleri kullanmamalısınız.

1.3 **Ehliyet.** Türk hukukuna göre **18 yaşını doldurmuş** ve ayırt etme gücüne sahip olmalısınız veya yasal temsilcinizin geçerli rızasına sahip olmalısınız. Çocuklara ilişkin olarak [Çocukların Gizliliği](MINORS_PRIVACY.md) ve Türk Medeni Kanunu hükümleri uygulanır.

1.4 **Emredici tüketici hakları.** Bu Şartlar, **6502 sayılı Tüketicinin Korunması Hakkında Kanun** ve ilgili mevzuattan doğan haklarınızı ortadan kaldırmaz veya sınırlamaz. Çelişki hâlinde emredici hükümler önceliklidir.

## 2. Hizmetler

| Hizmet | Açıklama |
|---|---|
| **Encre Agent** | Yerel öncelikli ajan istemcisi; Rust motoru (Encre Agent Core), Python kütüphanesi (Encre Agent Harness), **28 sohbet platformu entegrasyonu**, **53 LLM sağlayıcısı** ve **256 eklenti paketi** ile Python çalışma zamanı ve Electron masaüstü (Encre Agent Desktop) |
| **PiscesLx** | LLM barındırma, ince ayar ve barındırılan çıkarım |
| **Dunimd Enterprise** | Kurumsal ürünler ve yönetim işlevleri |
| **StadionOS** | İşletim sistemi projesi (ayrı lisans) |
| **Dunimd Cloud** | Barındırılan bulut hizmetleri |
| **Dunimd Studio** | Oluşturma ve yönetim araçları |
| **Dunimd Support** | Destek ve yardım hizmetleri |

2.2 Encre Agent'ın temel işlevleri **yerelde** çalışır; bulut özellikleri her zaman isteğe bağlıdır ve açık etkinleştirmenizi gerektirir. Veri akışları [Veri İşleme](DATA_PROCESSING.md) belgesinde açıklanmıştır.

## 3. Hesaplar ve güvenlik

3.1 Hesap tabanlı hizmetlerde doğru bilgi vermeli ve hesabınızı güncel tutmalısınız.

3.2 Erişim bilgilerinizin **gizliliğinden** ve hesabınız altında gerçekleşen tüm işlemlerden siz sorumlusunuz. API anahtarları **AES-256-GCM** ile şifrelenerek saklanır; anahtarları paylaşmamalısınız.

3.3 Yetkisiz erişim şüphesini derhâl **dunimd@outlook.com** adresine bildirmelisiniz.

3.4 Kötüye kullanım, güvenlik riski veya mevzuata aykırılık hâlinde hesapları askıya alabiliriz.

## 4. Yazılım lisansı ve açık kaynak bileşenler

4.1 **Encre Agent**, **Apache License 2.0** kapsamında açık kaynak olarak sunulur (depo: https://github.com/Dunimd/encre-agent ve https://gitee.com/dunimd/encre-agent; `LICENSE` dosyası).

4.2 Diğer Dunimd bileşenleri ve barındırılan hizmetler bu Şartlar ve varsa sipariş formu kapsamında sunulur. Üçüncü taraf bileşenler kendi lisanslarına tabidir.

4.3 Kanunen izin verilen ölçüde **tersine mühendislik** yasaktır; emredici haklar (özellikle **5846 sayılı Fikir ve Sanat Eserleri Kanunu**) saklıdır.

4.4 Hizmetleri **rakip model eğitimi** amacıyla kullanmak yazılı anlaşma olmaksızın yasaktır.

## 5. Kabul edilebilir kullanım ve içerik

5.1 [İçerik Kuralları](CONTENT_GUIDELINES.md) belgesine uymalısınız. Özellikle hukuka aykırı içerik, hizmet kötüye kullanımı, güvenlik ve hız sınırlarının aşılması, kötü amaçlı yazılım yayılması, kimlik taklidi ve erişim bilgilerinin yetkisiz paylaşımı yasaktır.

5.2 Barındırılan erişimin **yeniden satışı** veya devri, ayrı bir anlaşma olmaksızın yasaktır.

5.3 İhlâl hâlinde [İçerik Kuralları](CONTENT_GUIDELINES.md) uyarınca askıya alma dâhil tedbirler uygulayabiliriz.

## 6. Yapay zekâ çıktıları, fikri mülkiyet ve kullanıcı içerikleri

6.1 **İçerikleriniz sizindir.** Girdiğiniz içerikler ve üretilen çıktılar üzerindeki haklar, kanunen izin verilen ölçüde sizde kalır.

6.2 **Doğruluk garantisi yok.** Yapay zekâ çıktıları olasılıksaldır ve hatalı olabilir. Sonuçları profesyonel, hukuki, tıbbi, mali veya güvenlik açısından kritik kullanımlardan önce doğrulamalısınız.

6.3 **Rıza olmadan eğitim yok.** Açık rızanız olmadan içeriklerinizle model eğitmeyiz.

6.4 **Üçüncü taraf hakları.** İçeriklerinizin üçüncü taraf haklarını ihlâl etmediğinden emin olmalısınız. Sentetik medya etiketlenmelidir.

6.5 **Geri bildirim.** Bize geri bildirim sağlarsanız, ücretsiz olarak kullanabiliriz; bu durum içeriklerinize ilişkin haklarınızı etkilemez.

## 7. Üçüncü taraf hizmetler ve entegrasyonlar

7.1 Kendi yapay zekâ sağlayıcılarınızı ve entegrasyonlarınızı yapılandırabilirsiniz. Bu durumda içerikler **doğrudan cihazdan** sağlayıcıya aktarılır; Dunimd aracı değildir.

7.2 Üçüncü taraf hizmetler için sağlayıcının şartları ve gizlilik bildirimi geçerlidir. Dunimd, kanunen izin verilen ölçüde üçüncü taraflardan sorumlu değildir.

## 8. Ücretli hizmetler, faturalama ve tüketici hakları

8.1 Fiyatlar, vergiler ve faturalama dönemi siparişte belirtilir. Fiyat değişikliklerini önceden bildiririz.

8.2 **Otomatik yenileme.** Abonelikler, süre bitmeden iptal edilmediği takdirde otomatik olarak yenilenir; iptal imkânı açıkça belirtilir.

8.3 **İptal.** Aboneliği her zaman dönem sonu için iptal edebilirsiniz. Ödenmiş hizmet bedelleri, kanunen izin verilen ölçüde iade edilmez.

8.4 **Cayma hakkı ve iade.** **Mesafeli Sözleşmeler** kapsamında **14 günlük cayma hakkınız** saklıdır. Dijital içerik veya yazılım lisansının ifasına başlandığında, cayma hakkının tüketicinin onayıyla ve yasal bilgilendirme yapılarak kullanılması hâlinde **dijital içerik istisnası** uygulanabilir. Ayıplı hizmet hâlinde 6502 sayılı Kanundan doğan haklarınız saklıdır.

## 9. Sorumluluk sınırlamaları

9.1 Hizmetler, kanunen izin verilen ölçüde **„olduğu gibi"** ve **„mevcut hâliyle"** sunulur.

9.2 Dunimd, kanunen izin verilen ölçüde **dolaylı zararlar**, **kâr kaybı** veya **veri kaybından** sorumlu tutulamaz.

9.3 Sorumluluk, **son 12 ayda ödenen ücretler** veya kanuni asgari tutarla sınırlıdır.

9.4 Bu sınırlamalar **ağır ihmal**, **kast**, **dolandırıcılık**, **kişiye verilen zarar** ve emredici kanuni sorumluluk hâllerinde uygulanmaz.

## 10. Tazminat

10.1 Kanunen izin verilen ölçüde, hukuka aykırı kullanımınızdan veya içeriklerinizden doğan üçüncü taraf taleplerine karşı Dunimd'i tazmin etmeyi kabul edersiniz.

10.2 Bu yükümlülük, talebin Dunimd'in kusurundan kaynaklandığı ölçüde uygulanmaz.

## 11. Askıya alma ve sona erme

11.1 İhlâl veya güvenlik riski hâlinde hizmeti askıya alabilir veya sona erdirebiliriz.

11.2 Sona ermeden sonra niteliği gereği devam etmesi gereken hükümler (sorumluluk, tazminat, fikri mülkiyet) yürürlükte kalır.

11.3 Yerel veriler cihazınızda kalır; hesapla ilgili veriler [Gizlilik Politikası](PRIVACY.md) uyarınca silinir.

## 12. Bu Şartlarda değişiklik

12.1 Önemli değişiklikleri **en az 30 gün** önceden bildiririz. Kabul etmiyorsanız Hizmetleri kullanmayı bırakabilirsiniz.

12.2 Yürürlük tarihinden sonra kullanıma devam etmeniz, kanunen izin verilen ölçüde kabul sayılır. Emredici haklar saklıdır.

## 13. Uygulanacak hukuk, uyuşmazlıklar ve iletişim

13.1 **Türk hukuku** uygulanır; emredici tüketici hükümleri ve tüketicinin yerleşim yerindeki yetkili mahkeme/tüketici hakem heyeti hakları saklıdır.

13.2 Uyuşmazlıkları öncelikle **iyi niyetle** çözmeye çalışırız. Sonrasında yetkili **mahkemeler ve tüketici hakem heyetleri** görevlidir.

13.3 **İletişim:** dunimd@outlook.com · https://dunimd.com · Güvenlik: [docs/SECURITY.md](../../../SECURITY.md).

---

*Bu belge, Türkiye'ye ilişkin Dunimd belgelerinin bir parçasıdır ve [Kullanıcı Sözleşmesi](USER_AGREEMENT.md) ile [Gizlilik Politikası](PRIVACY.md) ile birlikte okunur. Hukuki danışmanlık teşkil etmez. Emredici Türk mevzuatı önceliklidir.*
