#!/usr/bin/env python3
"""
Config Manager - Base class for config operations
Handles YAML loading, validation, and Central Hub API communication
"""
import os
import yaml
import httpx
import asyncio
import logging
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)


class ConfigManager:
    """Manages service configurations via Central Hub API"""

    def __init__(
        self,
        config_dir: str = "/mnt/g/khoirul/aitrading/project3/backend/configs",
        central_hub_url: str = None
    ):
        self.config_dir = Path(config_dir)
        self.central_hub_url = central_hub_url or os.getenv(
            'CENTRAL_HUB_URL',
            'http://localhost:7000'
        )
        self.client = httpx.AsyncClient(timeout=30.0)

    async def load_yaml_config(self, config_file: str) -> Dict:
        """
        Load and parse YAML configuration file

        Args:
            config_file: Path to YAML file (relative to config_dir)

        Returns:
            Parsed YAML as dictionary
        """
        file_path = self.config_dir / config_file

        if not file_path.exists():
            raise FileNotFoundError(f"Config file not found: {file_path}")

        logger.info(f"📖 Loading config: {file_path}")

        with open(file_path, 'r') as f:
            config = yaml.safe_load(f)

        # Validate required fields
        if 'service_name' in config:
            # Service-specific config
            required_fields = ['service_name', 'version', 'operational']
            for field in required_fields:
                if field not in config:
                    raise ValueError(f"Missing required field: {field}")

        logger.info(f"✅ Loaded config: {config.get('service_name', 'global')}")
        return config

    async def push_to_central_hub(
        self,
        service_name: str,
        config: Dict,
        overwrite: bool = False
    ) -> bool:
        """
        Push configuration to Central Hub API

        Args:
            service_name: Service identifier
            config: Configuration dictionary
            overwrite: If True, overwrite existing config

        Returns:
            True if successful
        """
        url = f"{self.central_hub_url}/api/v1/config/{service_name}"

        logger.info(f"📤 Pushing config to Central Hub: {service_name}")
        logger.info(f"   URL: {url}")

        try:
            # Check if config exists
            check_response = await self.client.get(url)

            if check_response.status_code == 200:
                if not overwrite:
                    logger.warning(f"⚠️  Config already exists for {service_name}")
                    logger.warning(f"   Use --overwrite to replace existing config")
                    return False
                else:
                    logger.info(f"🔄 Overwriting existing config for {service_name}")

            # Push config (POST creates, PUT updates)
            method = 'PUT' if check_response.status_code == 200 else 'POST'
            response = await self.client.request(
                method,
                url,
                json={
                    'service_name': service_name,
                    'config': config,
                    'updated_at': datetime.utcnow().isoformat()
                }
            )

            if response.status_code in [200, 201]:
                logger.info(f"✅ Config pushed successfully: {service_name}")
                logger.info(f"   Version: {config.get('version', 'unknown')}")
                return True
            else:
                logger.error(f"❌ Failed to push config: {response.status_code}")
                logger.error(f"   Response: {response.text}")
                return False

        except httpx.ConnectError:
            logger.error(f"❌ Cannot connect to Central Hub: {self.central_hub_url}")
            logger.error(f"   Make sure Central Hub is running")
            return False
        except Exception as e:
            logger.error(f"❌ Error pushing config: {e}", exc_info=True)
            return False

    async def pull_from_central_hub(self, service_name: str) -> Optional[Dict]:
        """
        Pull configuration from Central Hub API

        Args:
            service_name: Service identifier

        Returns:
            Configuration dictionary or None
        """
        url = f"{self.central_hub_url}/api/v1/config/{service_name}"

        logger.info(f"📥 Pulling config from Central Hub: {service_name}")

        try:
            response = await self.client.get(url)

            if response.status_code == 200:
                config = response.json()
                logger.info(f"✅ Config pulled successfully: {service_name}")
                return config
            elif response.status_code == 404:
                logger.warning(f"⚠️  Config not found: {service_name}")
                return None
            else:
                logger.error(f"❌ Failed to pull config: {response.status_code}")
                return None

        except Exception as e:
            logger.error(f"❌ Error pulling config: {e}", exc_info=True)
            return None

    async def export_to_yaml(
        self,
        service_name: str,
        output_file: str
    ) -> bool:
        """
        Export configuration from Central Hub to YAML file

        Args:
            service_name: Service identifier
            output_file: Output YAML file path

        Returns:
            True if successful
        """
        config = await self.pull_from_central_hub(service_name)

        if not config:
            return False

        output_path = self.config_dir / output_file

        logger.info(f"💾 Exporting config to: {output_path}")

        # Ensure directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, sort_keys=False)

        logger.info(f"✅ Config exported successfully")
        return True

    async def list_services(self) -> List[str]:
        """
        List all services with configs in Central Hub

        Returns:
            List of service names
        """
        url = f"{self.central_hub_url}/api/v1/configs"

        try:
            response = await self.client.get(url)

            if response.status_code == 200:
                services = response.json().get('services', [])
                logger.info(f"📋 Found {len(services)} service configs:")
                for service in services:
                    logger.info(f"   - {service}")
                return services
            else:
                logger.error(f"❌ Failed to list services: {response.status_code}")
                return []

        except Exception as e:
            logger.error(f"❌ Error listing services: {e}", exc_info=True)
            return []

    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
