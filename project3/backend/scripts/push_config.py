#!/usr/bin/env python3
"""
Push Config - Push single service configuration to Central Hub
Usage: python scripts/push_config.py <service-name> [--overwrite]
"""
import asyncio
import argparse
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.config_manager import ConfigManager


# Service name to YAML file mapping
SERVICE_CONFIG_MAP = {
    'dukascopy-historical': 'services/dukascopy-historical.yaml',
    'polygon-historical': 'services/polygon-historical.yaml',
    'polygon-live': 'services/polygon-live.yaml',
    'external-data-collector': 'services/external-data-collector.yaml',
    'tick-aggregator': 'services/tick-aggregator.yaml',
    'data-bridge': 'services/data-bridge.yaml',
}


async def main():
    parser = argparse.ArgumentParser(
        description='Push service configuration to Central Hub'
    )
    parser.add_argument(
        'service',
        choices=list(SERVICE_CONFIG_MAP.keys()),
        help='Service name to push config for'
    )
    parser.add_argument(
        '--overwrite',
        action='store_true',
        help='Overwrite existing configuration'
    )
    parser.add_argument(
        '--central-hub-url',
        default='http://localhost:7000',
        help='Central Hub API URL (default: http://localhost:7000)'
    )

    args = parser.parse_args()

    # Get config file path
    config_file = SERVICE_CONFIG_MAP[args.service]

    print("=" * 80)
    print("CONFIG PUSH TOOL - Push to Central Hub")
    print("=" * 80)
    print(f"Service: {args.service}")
    print(f"Config file: {config_file}")
    print(f"Central Hub: {args.central_hub_url}")
    print(f"Overwrite: {args.overwrite}")
    print("=" * 80)

    # Initialize config manager
    manager = ConfigManager(central_hub_url=args.central_hub_url)

    try:
        # Load YAML config
        config = await manager.load_yaml_config(config_file)

        # Extract service_name from config
        service_name = config.get('service_name', args.service)

        # Push to Central Hub
        success = await manager.push_to_central_hub(
            service_name=service_name,
            config=config,
            overwrite=args.overwrite
        )

        if success:
            print()
            print("=" * 80)
            print("✅ CONFIG PUSH SUCCESSFUL")
            print("=" * 80)
            print(f"Service: {service_name}")
            print(f"Version: {config.get('version', 'unknown')}")
            print()
            print("Next steps:")
            print(f"  1. Restart {service_name} service to pick up new config")
            print(f"  2. Check service logs for config loading")
            print(f"  3. Verify operational behavior")
            print("=" * 80)
            return 0
        else:
            print()
            print("=" * 80)
            print("❌ CONFIG PUSH FAILED")
            print("=" * 80)
            print("Please check the error messages above")
            print("=" * 80)
            return 1

    except FileNotFoundError as e:
        print(f"❌ Error: {e}")
        return 1
    except ValueError as e:
        print(f"❌ Config validation error: {e}")
        return 1
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        await manager.close()


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
