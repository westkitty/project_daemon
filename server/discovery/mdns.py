from zeroconf import IPVersion, ServiceInfo, Zeroconf
import socket
import logging
from .. import config

class DiscoveryManager:
    def __init__(self):
        self.zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
        self.service_info = None

    def register_service(self):
        desc = {'version': '0.1', 'name': 'daemon'}
        hostname = socket.gethostname()
        try:
            local_ip = socket.gethostbyname(hostname)
        except:
            local_ip = "127.0.0.1"

        self.service_info = ServiceInfo(
            "_daemon._tcp.local.",
            f"{hostname}._daemon._tcp.local.",
            addresses=[socket.inet_aton(local_ip)],
            port=config.PORT,
            properties=desc,
            server=f"{hostname}.local.",
        )
        self.zeroconf.register_service(self.service_info)
        logging.info(f"mDNS Service registered: {hostname} at {local_ip}:{config.PORT}")

    def unregister_service(self):
        if self.service_info:
            self.zeroconf.unregister_service(self.service_info)
            self.zeroconf.close()
            logging.info("mDNS Service unregistered.")

discovery_manager = DiscoveryManager()
