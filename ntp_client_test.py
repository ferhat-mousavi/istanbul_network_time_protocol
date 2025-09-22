"""
Simple NTP Client for testing Istanbul NTP Server
Usage: python ntp_client_test.py <server_ip> <port>
"""

import socket
import struct
import time
import sys
from datetime import datetime


class SimpleNTPClient:
    def __init__(self):
        # NTP epoch starts at 1900-01-01 00:00:00
        self.NTP_TO_SYSTEM_EPOCH = 2208988800

    def create_ntp_request(self):
        """Create a simple NTP request packet"""
        # NTP packet is 48 bytes
        packet = bytearray(48)
        
        # Set version (4) and mode (3 = client)
        packet[0] = 0x23  # 00100011: LI=0, VN=4, Mode=3
        
        return bytes(packet)

    def parse_ntp_response(self, data):
        """Parse NTP response packet"""
        if len(data) < 48:
            raise ValueError("Invalid NTP response packet size")
        
        # Extract transmit timestamp (last 8 bytes of response)
        transmit_timestamp_raw = struct.unpack('!II', data[40:48])
        
        # Convert to seconds since NTP epoch
        seconds = transmit_timestamp_raw[0]
        fraction = transmit_timestamp_raw[1]
        
        # Convert to system time
        system_time = seconds - self.NTP_TO_SYSTEM_EPOCH
        microseconds = int((fraction / 0x100000000) * 1000000)
        
        return system_time + (microseconds / 1000000)

    def query_ntp_server(self, server_ip, port, timeout=5):
        """Query NTP server and return the time"""
        try:
            print(f"Connecting to NTP server {server_ip}:{port}...")
            
            # Create socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(timeout)
            
            # Create and send NTP request
            request = self.create_ntp_request()
            send_time = time.time()
            
            sock.sendto(request, (server_ip, port))
            print(f"Request sent at: {datetime.fromtimestamp(send_time).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
            
            # Receive response
            data, addr = sock.recvfrom(48)
            receive_time = time.time()
            
            print(f"Response received from: {addr}")
            print(f"Response received at: {datetime.fromtimestamp(receive_time).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
            
            # Parse response
            server_time = self.parse_ntp_response(data)
            server_datetime = datetime.fromtimestamp(server_time)
            
            # Calculate round trip time
            round_trip_time = (receive_time - send_time) * 1000  # in milliseconds
            
            # Display results
            print(f"\n NTP Server Response:")
            print(f"   Server Time: {server_datetime.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
            print(f"   Local Time:  {datetime.fromtimestamp(receive_time).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
            print(f"   Round Trip:  {round_trip_time:.2f} ms")
            
            # Calculate time difference
            time_diff = server_time - receive_time
            if abs(time_diff) < 0.001:
                print(f"   Time Diff:   {time_diff*1000:.2f} ms (Very accurate)")
            elif abs(time_diff) < 0.1:
                print(f"   Time Diff:   {time_diff*1000:.2f} ms (Good)")
            else:
                print(f"   Time Diff:   {time_diff:.3f} seconds (Check sync)")
            
            sock.close()
            return True
            
        except socket.timeout:
            print(f"Timeout: No response from {server_ip}:{port}")
            return False
        except socket.gaierror as e:
            print(f"DNS Error: {e}")
            return False
        except ConnectionRefusedError:
            print(f"Connection refused to {server_ip}:{port}")
            return False
        except Exception as e:
            print(f"Error: {e}")
            return False
        finally:
            try:
                sock.close()
            except:
                pass


def main():
    if len(sys.argv) != 3:
        print("Usage: python ntp_client_test.py <server_ip> <port>")
        print("Example: python ntp_client_test.py localhost 10123")
        print("Example: python ntp_client_test.py 127.0.0.1 10123")
        sys.exit(1)
    
    server_ip = sys.argv[1]
    try:
        port = int(sys.argv[2])
    except ValueError:
        print("Error: Port must be a number")
        sys.exit(1)
    
    print(f"Istanbul NTP Client Test")
    print(f"Target: {server_ip}:{port}")
    print("-" * 50)
    
    client = SimpleNTPClient()
    success = client.query_ntp_server(server_ip, port)
    
    if success:
        print("\nTest completed successfully!")
    else:
        print("\nTest failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()
