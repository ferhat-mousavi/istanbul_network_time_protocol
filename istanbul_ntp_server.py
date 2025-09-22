"""
Advanced Istanbul NTP Server
"""

import socket
import struct
import time
import threading
import logging
import signal
import sys
import tomllib
import ipaddress
from datetime import datetime, timedelta
import pytz
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict, deque
import os


class RateLimiter:
    """IP bazlı rate limiting"""

    def __init__(self, max_requests_per_minute=60):
        self.max_requests = max_requests_per_minute
        self.requests = defaultdict(deque)
        self.lock = threading.Lock()

    def is_allowed(self, ip):
        """IP adresinin rate limit'e takılıp takılmadığını kontrol et"""
        with self.lock:
            now = datetime.now()
            minute_ago = now - timedelta(minutes=1)

            # Eski istekleri temizle
            while self.requests[ip] and self.requests[ip][0] < minute_ago:
                self.requests[ip].popleft()

            # Rate limit kontrolü
            if len(self.requests[ip]) >= self.max_requests:
                return False

            # İsteği kaydet
            self.requests[ip].append(now)
            return True


class AdvancedIstanbulNTPServer:
    def __init__(self, config_file="config.toml"):
        self.config = self.load_config(config_file)
        self.setup_logging()

        # Server ayarları
        server_config = self.config.get('server', {})
        self.host = server_config.get('host', '0.0.0.0')
        self.port = server_config.get('port', 123)
        self.stratum = server_config.get('stratum', 2)
        self.reference_id = server_config.get('reference_id', 'IST').encode('ascii')[:4].ljust(4, b'\x00')

        # Timezone ayarları
        timezone_config = self.config.get('timezone', {})
        timezone_name = timezone_config.get('timezone', 'Europe/Istanbul')
        self.target_tz = pytz.timezone(timezone_name)

        # Güvenlik ayarları
        security_config = self.config.get('security', {})
        self.rate_limiter = RateLimiter(
            security_config.get('rate_limit_per_ip', 60)
        )
        self.log_requests = security_config.get('log_requests', True)
        self.allowed_networks = self.parse_allowed_networks()

        # Performance ayarları
        performance_config = self.config.get('performance', {})
        self.max_connections = performance_config.get('max_connections', 1000)
        self.socket_timeout = performance_config.get('socket_timeout', 5)
        thread_pool_size = performance_config.get('thread_pool_size', 100)

        self.thread_pool = ThreadPoolExecutor(max_workers=thread_pool_size if thread_pool_size > 0 else None)

        # Server state
        self.running = False
        self.socket = None
        self.stats = {
            'requests_total': 0,
            'requests_blocked': 0,
            'requests_served': 0,
            'start_time': None
        }

        # NTP sabitleri
        self.NTP_TO_SYSTEM_EPOCH = 2208988800

        self.logger.info(f"Istanbul NTP Server initialized")
        self.logger.info(f"Target timezone: {timezone_name}")
        self.logger.info(f"Listen on: {self.host}:{self.port}")

    def load_config(self, config_file):
        """Konfigürasyon dosyasını yükle"""
        if not os.path.isabs(config_file):
            # Relative path ise script'in bulunduğu dizinden oku
            script_dir = os.path.dirname(os.path.abspath(__file__))
            config_file = os.path.join(script_dir, config_file)
        
        if os.path.exists(config_file):
            try:
                with open(config_file, 'rb') as f:
                    config = tomllib.load(f)
                print(f"Configuration loaded from {config_file}")
                return config
            except Exception as e:
                print(f"Error loading config file {config_file}: {e}")
                return {}
        else:
            print(f"Configuration file {config_file} not found, using defaults")
            return {}

    def setup_logging(self):
        """Logging sistemini kur"""
        logging_config = self.config.get('logging', {})
        log_level = getattr(logging, logging_config.get('level', 'INFO').upper())
        log_file = logging_config.get('file', 'logs/istanbul-ntp.log')
        console_logging = logging_config.get('console', True)

        handlers = []

        # File handler
        try:
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(
                logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            )
            handlers.append(file_handler)
        except PermissionError:
            print(f"Warning: Cannot write to {log_file}, skipping file logging")

        # Console handler
        if console_logging:
            console_handler = logging.StreamHandler()
            console_handler.setFormatter(
                logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            )
            handlers.append(console_handler)

        # Setup logger
        logging.basicConfig(
            level=log_level,
            handlers=handlers,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )

        self.logger = logging.getLogger(__name__)

    def parse_allowed_networks(self):
        """İzin verilen network'leri parse et"""
        security_config = self.config.get('security', {})
        networks_list = security_config.get('allowed_networks', [])
        
        if not networks_list:
            return None  # Herkese izin ver

        networks = []
        for network_str in networks_list:
            try:
                network = ipaddress.ip_network(network_str.strip(), strict=False)
                networks.append(network)
            except ValueError as e:
                if hasattr(self, 'logger'):
                    self.logger.warning(f"Invalid network in config: {network_str} - {e}")
                else:
                    print(f"Invalid network in config: {network_str} - {e}")

        return networks if networks else None

    def is_ip_allowed(self, ip_str):
        """IP adresinin izin verilen network'lerde olup olmadığını kontrol et"""
        if not self.allowed_networks:
            return True  # Network kısıtlaması yok

        try:
            ip = ipaddress.ip_address(ip_str)
            for network in self.allowed_networks:
                if ip in network:
                    return True
            return False
        except ValueError:
            return False

    def get_target_time(self):
        """Hedef timezone'daki zamanı NTP timestamp formatında döner"""
        # Target timezone'daki mevcut zaman
        target_time = datetime.now(self.target_tz)

        # Debug için log ekle
        self.logger.debug(f"Target timezone time: {target_time.strftime('%Y-%m-%d %H:%M:%S %Z %z')}")
        
        # Unix timestamp'i al (timezone-aware datetime'dan)
        unix_timestamp = target_time.timestamp()

        # NTP timestamp'e çevir (1900'den itibaren saniye)
        ntp_timestamp = unix_timestamp + self.NTP_TO_SYSTEM_EPOCH

        self.logger.debug(f"NTP timestamp: {ntp_timestamp}")
        return ntp_timestamp

    def create_ntp_response(self, request_data, client_addr):
        """NTP response paketi oluştur"""
        try:
            if len(request_data) < 48:
                self.logger.warning(f"Invalid request size from {client_addr}: {len(request_data)}")
                return None

            # NTP response paketi (48 byte)
            response = bytearray(48)

            # Header bilgileri
            response[0] = 0x24  # Leap Indicator (0), Version (4), Mode (4 = server)
            response[1] = self.stratum  # Stratum
            response[2] = 0x06  # Poll interval (6 = 64 seconds)
            response[3] = 0xEC  # Precision (-20 = ~1 microsecond)

            # Root delay ve root dispersion
            struct.pack_into('!I', response, 4, 0x00000100)  # Root delay
            struct.pack_into('!I', response, 8, 0x00000100)  # Root dispersion

            # Reference identifier
            response[12:16] = self.reference_id

            # Target timezone saatini al
            current_ntp_time = self.get_target_time()
            seconds = int(current_ntp_time)
            fraction = int((current_ntp_time - seconds) * 0x100000000)

            # Reference timestamp
            struct.pack_into('!I', response, 16, seconds)
            struct.pack_into('!I', response, 20, fraction)

            # Origin timestamp (client'ın gönderdiği zaman)
            if len(request_data) >= 48:
                origin_seconds = struct.unpack('!I', request_data[40:44])[0]
                origin_fraction = struct.unpack('!I', request_data[44:48])[0]
                struct.pack_into('!I', response, 24, origin_seconds)
                struct.pack_into('!I', response, 28, origin_fraction)

            # Receive timestamp
            struct.pack_into('!I', response, 32, seconds)
            struct.pack_into('!I', response, 36, fraction)

            # Transmit timestamp (güncel zaman)
            current_ntp_time = self.get_target_time()
            seconds = int(current_ntp_time)
            fraction = int((current_ntp_time - seconds) * 0x100000000)

            struct.pack_into('!I', response, 40, seconds)
            struct.pack_into('!I', response, 44, fraction)

            # Log
            if self.log_requests:
                target_time = datetime.now(self.target_tz)
                self.logger.info(
                    f"Served {self.target_tz.zone} time to {client_addr}: {target_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")

            return bytes(response)

        except Exception as e:
            self.logger.error(f"Error creating NTP response for {client_addr}: {e}")
            return None

    def handle_request(self, data, addr):
        """NTP isteğini işle"""
        try:
            self.stats['requests_total'] += 1
            client_ip = addr[0]

            # IP kontrolü
            if not self.is_ip_allowed(client_ip):
                self.logger.warning(f"Request from blocked network: {client_ip}")
                self.stats['requests_blocked'] += 1
                return

            # Rate limiting
            if not self.rate_limiter.is_allowed(client_ip):
                self.logger.warning(f"Rate limit exceeded for {client_ip}")
                self.stats['requests_blocked'] += 1
                return

            # Response oluştur ve gönder
            response = self.create_ntp_response(data, addr)
            if response:
                self.socket.sendto(response, addr)
                self.stats['requests_served'] += 1
            else:
                self.logger.warning(f"Failed to create response for {addr}")

        except Exception as e:
            self.logger.error(f"Error handling request from {addr}: {e}")

    def print_stats(self):
        """İstatistikleri yazdır"""
        if self.stats['start_time']:
            uptime = datetime.now() - self.stats['start_time']
            self.logger.info(f"Stats - Uptime: {uptime}, Total: {self.stats['requests_total']}, "
                             f"Served: {self.stats['requests_served']}, Blocked: {self.stats['requests_blocked']}")

    def start(self):
        """NTP sunucusunu başlat"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.settimeout(self.socket_timeout)

            self.socket.bind((self.host, self.port))
            self.running = True
            self.stats['start_time'] = datetime.now()

            self.logger.info(f"Istanbul NTP Server started on {self.host}:{self.port}")
            current_time = datetime.now(self.target_tz)
            self.logger.info(f"Current {self.target_tz.zone} time: {current_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")

            # İstatistik yazdırma thread'i
            def stats_printer():
                while self.running:
                    time.sleep(300)  # 5 dakikada bir
                    if self.running:
                        self.print_stats()

            stats_thread = threading.Thread(target=stats_printer, daemon=True)
            stats_thread.start()

            # Ana döngü
            while self.running:
                try:
                    data, addr = self.socket.recvfrom(1024)

                    # Thread pool ile işle
                    self.thread_pool.submit(self.handle_request, data, addr)

                except socket.timeout:
                    continue
                except Exception as e:
                    if self.running:
                        self.logger.error(f"Error in main loop: {e}")

        except PermissionError:
            self.logger.error("Permission denied. NTP port 123 requires root privileges.")
            self.logger.info("Try running with sudo or use a different port")
            return False
        except Exception as e:
            self.logger.error(f"Failed to start NTP server: {e}")
            return False

    def stop(self):
        """Sunucuyu durdur"""
        self.logger.info("Stopping Istanbul NTP Server...")
        self.running = False

        if self.socket:
            self.socket.close()

        if self.thread_pool:
            self.thread_pool.shutdown(wait=True)

        self.print_stats()
        self.logger.info("Istanbul NTP Server stopped")


# Global değişken
ntp_server = None


def signal_handler(signum, frame):
    """Signal handler for graceful shutdown"""
    if ntp_server:
        ntp_server.logger.info(f"Received signal {signum}")
        ntp_server.stop()
    sys.exit(0)


def main():
    global ntp_server

    # Signal handler'ları kaydet
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Config dosyası yolu
    config_file = "config.toml"
    if len(sys.argv) > 1:
        config_file = sys.argv[1]

    # NTP sunucusunu başlat
    ntp_server = AdvancedIstanbulNTPServer(config_file)

    try:
        ntp_server.start()
    except KeyboardInterrupt:
        ntp_server.logger.info("Keyboard interrupt received")
    finally:
        if ntp_server:
            ntp_server.stop()


if __name__ == "__main__":
    main()