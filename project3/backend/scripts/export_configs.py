#!/usr/bin/env python3
"""
Export Configs - Export configurations from Central Hub to YAML files
Usage: python scripts/export_configs.py [--service <service-name>] [--all]
"""
import asyncio
import argparse
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.config_manager import ConfigManager


# Service name to output file mapping
SERVICE_OUTPUT_MAP = {
    'dukascopy-historical-downloader': 'services/dukascopy-historical.yaml',
    'polygon-historical-downloader': 'services/polygon-historical.yaml',
    'polygon-live-collector': 'services/polygon-live.yaml',
    'external-data-collector': 'services/external-data-collector.yaml',
}


async def export_single_config(
    manager: ConfigManager,
    service_name: str,
    output_file: str
) -> bool:
    """Export a single service config"""
    try:
        print()
        print(f"📥 Exporting: {service_name}")
        print(f"   Output file: {output_file}")

        # Export to YAML
        success = await manager.export_to_yaml(service_name, output_file)

        if success:
            print(f"✅ Success: {service_name}")
        else:
            print(f"❌ Failed: {service_name}")

        return success

    except Exception as e:
        print(f"❌ Error exporting {service_name}: {e}")
        return False


async def main():
    parser = argparse.ArgumentParser(
        description='Export configurations from Central Hub to YAML files'
    )
    parser.add_argument(
        '--service',
        choices=list(SERVICE_OUTPUT_MAP.keys()),
        help='Service name to export (default: export all)'
    )
    parser.add_argument(
        '--all',
        action='store_true',
        help='Export all service configurations'
    )
    parser.add_argument(
        '--central-hub-url',
        default='http://localhost:7000',
        help='Central Hub API URL (default: http://localhost:7000)'
    )

    args = parser.parse_args()

    # Determine which services to export
    if args.service:
        services_to_export = [(args.service, SERVICE_OUTPUT_MAP[args.service])]
    elif args.all:
        services_to_export = list(SERVICE_OUTPUT_MAP.items())
    else:
        # Default: export all
        services_to_export = list(SERVICE_OUTPUT_MAP.items())

    print("=" * 80)
    print("CONFIG EXPORT TOOL - Export from Central Hub")
    print("=" * 80)
    print(f"Services: {len(services_to_export)}")
    print(f"Central Hub: {args.central_hub_url}")
    print("=" * 80)

    # Initialize config manager
    manager = ConfigManager(central_hub_url=args.central_hub_url)

    results = []

    try:
        # Export all configs
        for service_name, output_file in services_to_export:
            success = await export_single_config(
                manager,
                service_name,
                output_file
            )
            results.append((service_name, success))

        # Print summary
        print()
        print("=" * 80)
        print("EXPORT SUMMARY")
        print("=" * 80)

        successful = [name for name, success in results if success]
        failed = [name for name, success in results if not success]

        print(f"✅ Successful: {len(successful)}/{len(results)}")
        for name in successful:
            print(f"   - {name}")

        if failed:
            print()
            print(f"❌ Failed: {len(failed)}/{len(results)}")
            for name in failed:
                print(f"   - {name}")

        print()
        print("=" * 80)

        if len(successful) == len(results):
            print("✅ ALL CONFIGS EXPORTED SUCCESSFULLY")
            print()
            print("Exported configs are now in:")
            print(f"  {Path(__file__).parent.parent / 'configs'}")
            print()
            print("These YAML files are the source of truth for disaster recovery")
            print("=" * 80)
            return 0
        else:
            print("⚠️  SOME CONFIGS FAILED TO EXPORT")
            print("Please check the error messages above")
            print("=" * 80)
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
