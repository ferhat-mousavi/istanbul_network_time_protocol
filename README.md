# Istanbul Network Time Protocol Server

Istanbul NTP Server - Her istemciye İstanbul saatini dönen özelleştirilmiş NTP sunucusu.

## Proje Hakkında

Bu proje, standart NTP protokolünü kullanarak istemcilere İstanbul saatini (Europe/Istanbul timezone) döndüren özelleştirilmiş bir NTP sunucusudur. Sunucu, yerel sistem saatinden bağımsız olarak her zaman İstanbul saatini referans alır ve bu saati NTP formatında istemcilere sunar.

## Özellikler

- **İstanbul Saati Desteği**: Her zaman İstanbul timezone'ını (Europe/Istanbul) referans alır
- **Rate Limiting**: IP bazlı istek sınırlaması ile DDoS koruması
- **Ağ Güvenliği**: Belirli IP aralıklarından gelen istekleri filtreleme
- **Thread Pool**: Yüksek performans için çoklu thread desteği
- **Detaylı Logging**: İstek logları ve sistem durumu takibi
- **Konfigürasyon Desteği**: TOML formatında esnek konfigürasyon
- **İstatistik Takibi**: Sunucu performansı ve istek istatistikleri

## Kurulum

### Gereksinimler

Python 3.7 veya üzeri gereklidir. Gerekli paketleri yüklemek için:

```bash
pip install -r requirements.txt
```

### Konfigürasyon

Sunucu `config.toml` dosyasından konfigürasyonunu okur. Örnek konfigürasyon:

```toml
[server]
host = "0.0.0.0"
port = 10123
stratum = 2
reference_id = "IST"

[timezone]
timezone = "Europe/Istanbul"

[security]
rate_limit_per_ip = 60
log_requests = true
allowed_networks = []

[performance]
max_connections = 1000
socket_timeout = 5
thread_pool_size = 100
```

## Kullanım

### Sunucuyu Başlatma

```bash
# Varsayılan konfigürasyon ile
python istanbul_ntp_server.py

# Özel konfigürasyon dosyası ile
python istanbul_ntp_server.py custom_config.toml
```

### Test Etme

Sunucuyu test etmek için dahili test client'ını kullanabilirsiniz:

```bash
python ntp_client_test.py localhost 10123
```

### Standart NTP Client ile Test

Sunucunuzu herhangi bir standart NTP client ile test edebilirsiniz:

```bash
# Linux/Mac
ntpdate -q localhost -p 10123

# Windows
w32tm /stripchart /computer:localhost:10123 /samples:1
```

## Konfigürasyon Detayları

### Server Ayarları

- `host`: Sunucunun dinleyeceği IP adresi (0.0.0.0 = tüm arayüzler)
- `port`: NTP portu (123 root gerektirir, test için 10123 önerilir)
- `stratum`: NTP stratum seviyesi (1-15 arası)
- `reference_id`: 4 karakterlik referans kimliği

### Timezone Ayarları

- `timezone`: Hedef timezone (pytz formatında, örn: "Europe/Istanbul")

### Güvenlik Ayarları

- `rate_limit_per_ip`: IP başına dakikada maksimum istek sayısı
- `log_requests`: İstek loglamasını etkinleştir/devre dışı bırak
- `allowed_networks`: İzin verilen IP aralıkları (CIDR formatında)

### Performans Ayarları

- `max_connections`: Maksimum eşzamanlı bağlantı sayısı
- `socket_timeout`: Socket timeout süresi (saniye)
- `thread_pool_size`: Thread pool boyutu (0 = sınırsız)

## Log Dosyaları

Sunucu logları varsayılan olarak `logs/istanbul-ntp.log` dosyasına yazılır. Log seviyesi konfigürasyon dosyasından ayarlanabilir:

```toml
[logging]
level = "INFO"
file = "logs/istanbul-ntp.log"
console = true
```

## Güvenlik Notları

- NTP port 123 kullanmak için root/administrator yetkileri gerekir
- Production ortamında `allowed_networks` ayarını kullanarak erişimi sınırlayın
- Rate limiting ayarlarını ağınıza göre optimize edin
- Firewall kurallarını uygun şekilde yapılandırın

## Teknik Detaylar

### NTP Protokol Desteği

- NTP Version 4 uyumlu
- RFC 5905 standartlarına uygun
- 48 byte NTP paket formatı
- Microsecond hassasiyeti

### Timezone Yönetimi

Sunucu, İstanbul saatini doğru şekilde hesaplamak için:
1. `datetime.now(istanbul_tz)` ile İstanbul saatini alır
2. `timestamp()` metodu ile UTC timestamp'e çevirir
3. NTP epoch'una (1900-01-01) göre ayarlar
4. NTP paketinde istemciye gönderir

### Performans Optimizasyonları

- Thread pool ile eşzamanlı istek işleme
- Rate limiting ile kaynak koruması
- Socket timeout ile hanging connection önleme
- Memory efficient request tracking

## Sorun Giderme

### Port 123 Erişim Hatası

```
Permission denied. NTP port 123 requires root privileges.
```

Çözüm: Root yetkileri ile çalıştırın veya farklı port kullanın:

```bash
sudo python istanbul_ntp_server.py
# veya
# config.toml'de port = 10123 ayarlayın
```

### Timezone Hatası

```
UnknownTimeZoneError: 'Invalid/Timezone'
```

Çözüm: Geçerli bir pytz timezone kullanın. Mevcut timezone'ları görmek için:

```python
import pytz
print(pytz.all_timezones)
```

### Konfigürasyon Dosyası Bulunamadı

Sunucu konfigürasyon dosyası bulamazsa varsayılan ayarları kullanır. Özel konfigürasyon için dosya yolunu kontrol edin.

## Geliştirme

### Test Ortamı

Geliştirme için test ortamı kurmak:

```bash
# Geliştirme bağımlılıklarını yükle
pip install -r requirements.txt

# Test port ile başlat
python istanbul_ntp_server.py
```

### Kod Yapısı

- `AdvancedIstanbulNTPServer`: Ana sunucu sınıfı
- `RateLimiter`: IP bazlı rate limiting
- `get_target_time()`: İstanbul saati hesaplama
- `create_ntp_response()`: NTP paketi oluşturma
- `handle_request()`: İstek işleme

## Lisans

Bu proje MIT lisansı altında lisanslanmıştır. Detaylar için LICENSE dosyasına bakınız.

## Katkıda Bulunma

1. Projeyi fork edin
2. Feature branch oluşturun (`git checkout -b feature/amazing-feature`)
3. Değişikliklerinizi commit edin (`git commit -m 'Add amazing feature'`)
4. Branch'inizi push edin (`git push origin feature/amazing-feature`)
5. Pull Request oluşturun

## İletişim

Proje ile ilgili sorularınız için GitHub Issues kullanabilirsiniz.
