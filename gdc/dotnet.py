"""
Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
SPDX-License-Identifier: MIT-0

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify,
merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

"""
.NET package compatibility checker for Graviton Dependency Checker (GDC)
"""

import json
import requests
try:
    from defusedxml.ElementTree import parse as ET_parse
    from defusedxml import ElementTree as ET
except ImportError:
    print("Error: defusedxml is required for secure XML parsing.")
    print("Please install it with: pip install defusedxml")
    import sys
    sys.exit(1)

# Optional import for encoding detection
try:
    import chardet
    HAS_CHARDET = True
except ImportError:
    HAS_CHARDET = False

from typing import Dict, List, Tuple
from .base import BasePackageChecker, PackageResult


class DotNetPackageChecker(BasePackageChecker):
    """.NET package compatibility checker."""
    
    @property
    def programming_language(self) -> str:
        return 'dotnet'
    
    def parse_dependencies(self, file_path: str) -> List[Tuple[str, str]]:
        """Parse .NET .csproj file and extract PackageReference information with robust error handling."""
        packages = []
        
        try:
            # First, try to read and validate the file content
            content, error_details = self._read_xml_file_safely(file_path)
            if not content:
                if error_details:
                    raise ValueError(f"XML parsing failed: {error_details}")
                else:
                    raise ValueError(f"Unable to read or parse XML content from {file_path}")
            
            # Parse the XML content
            root = ET.fromstring(content)
            
            # Find all PackageReference elements
            package_refs = root.findall('.//PackageReference')
            
            for ref in package_refs:
                include = ref.get('Include')
                version = ref.get('Version')
                
                if include:
                    # Version might be in attribute or child element
                    if not version:
                        version_elem = ref.find('Version')
                        version = version_elem.text if version_elem is not None else "unknown"
                    
                    packages.append((include, version or "unknown"))
        
        except ET.ParseError as e:
            error_msg = f"Invalid XML format in .NET project file: {str(e)}"
            print(f"Error parsing XML in {file_path}: {error_msg}")
            raise ValueError(error_msg)
        except FileNotFoundError:
            error_msg = f"File not found: {file_path}"
            print(f"Error: {error_msg}")
            raise FileNotFoundError(error_msg)
        except Exception as e:
            error_msg = f"Unexpected error parsing .NET project file: {str(e)}"
            print(f"Error parsing {file_path}: {error_msg}")
            raise ValueError(error_msg)
        
        return packages
    
    def _read_xml_file_safely(self, file_path: str) -> tuple[str, str]:
        """Safely read XML file with encoding detection and content validation.
        
        Returns:
            tuple: (content, error_details) where content is None if failed
        """
        last_error = ""
        
        try:
            # First, try reading with UTF-8 (most common)
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Basic validation - check if it looks like XML
            if not content.strip():
                return None, "File is empty"
            
            if not content.strip().startswith('<'):
                return None, "File does not appear to contain XML (doesn't start with '<')"
            
            # Try to parse to validate XML structure
            try:
                ET.fromstring(content)
                return content, ""
            except ET.ParseError as e:
                last_error = f"XML parsing error with UTF-8 encoding: {str(e)}"
        
        except UnicodeDecodeError as e:
            last_error = f"UTF-8 decoding failed: {str(e)}"
        except FileNotFoundError:
            return None, f"File not found: {file_path}"
        except PermissionError:
            return None, f"Permission denied reading file: {file_path}"
        
        # Try encoding detection if chardet is available
        if HAS_CHARDET:
            try:
                # Read as bytes and detect encoding
                with open(file_path, 'rb') as f:
                    raw_content = f.read()
                
                if not raw_content:
                    return None, "File is empty"
                
                # Detect encoding
                detected = chardet.detect(raw_content)
                encoding = detected.get('encoding', 'utf-8')
                confidence = detected.get('confidence', 0)
                
                if encoding and encoding.lower() != 'utf-8' and confidence > 0.7:
                    try:
                        # Try with detected encoding
                        content = raw_content.decode(encoding)
                        
                        # Validate XML structure
                        if content.strip().startswith('<'):
                            try:
                                ET.fromstring(content)
                                return content, ""
                            except ET.ParseError as e:
                                last_error = f"XML parsing error with {encoding} encoding: {str(e)}"
                    except UnicodeDecodeError as e:
                        last_error = f"Decoding failed with detected encoding {encoding}: {str(e)}"
            
            except Exception as e:
                last_error = f"Encoding detection failed: {str(e)}"
        
        # Last resort: try common encodings
        common_encodings = ['utf-16', 'utf-16-le', 'utf-16-be', 'windows-1252', 'iso-8859-1']
        for encoding in common_encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    content = f.read()
                
                if content.strip().startswith('<'):
                    try:
                        ET.fromstring(content)
                        return content, ""
                    except ET.ParseError as e:
                        last_error = f"XML parsing error with {encoding} encoding: {str(e)}"
                        continue
            
            except (UnicodeDecodeError, UnicodeError):
                continue
            except Exception as e:
                last_error = f"Error with {encoding} encoding: {str(e)}"
        
        return None, last_error or "Unable to parse XML with any supported encoding"
    
    def check_package_compatibility(self, package_name: str, current_version: str = "") -> PackageResult:
        """Check if a .NET package has ARM64 support using enhanced NuGet metadata analysis."""
        result = PackageResult(
            name=package_name,
            current_version=current_version,
            latest_version='Unknown',
            status='Unknown'
        )
        
        try:
            # Get package info from NuGet API
            url = f"https://api.nuget.org/v3-flatcontainer/{package_name.lower()}/index.json"
            
            response_data = self.network.make_request_with_backoff(url, max_retries=2, timeout=3)
            data = json.loads(response_data)
            
            # Get latest version
            versions = data.get('versions', [])
            if not versions:
                result.status = 'Package Not Found'
                result.remarks = f"Package '{package_name}' not found on NuGet"
                return result
            
            result.latest_version = versions[-1]  # Last version is typically the latest
            
            # Enhanced compatibility assessment with metadata analysis
            compatibility_result = self._determine_dotnet_compatibility(package_name)
            result.status = compatibility_result
            
            # Add detailed remarks based on analysis
            if compatibility_result == 'Compatible':
                result.remarks = "Verified ARM64 compatible through whitelist or metadata analysis"
            elif compatibility_result == 'Likely Compatible':
                result.remarks = "High confidence ARM64 compatibility based on modern frameworks and dependencies"
            elif compatibility_result == 'Likely Incompatible':
                result.remarks = "Potential ARM64 compatibility issues detected in metadata"
            else:
                result.remarks = "Insufficient metadata for automated compatibility assessment"
        
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                result.status = 'Package Not Found'
                result.remarks = f"Package '{package_name}' not found on NuGet"
            else:
                result.status = 'Manual Verification Required'
                result.remarks = f"HTTP Error {e.response.status_code} prevented compatibility check: {e.response.reason}"
        
        except requests.exceptions.RequestException as e:
            result.status = 'Manual Verification Required'
            result.remarks = f"Network error prevented compatibility check: {str(e)}"
        
        except Exception as e:
            error_msg = str(e)
            if 'timed out' in error_msg.lower() or 'timeout' in error_msg.lower():
                result.status = 'Manual Verification Required'
                result.remarks = f"NuGet API timeout - manual verification required"
            else:
                result.status = 'Manual Verification Required'
                result.remarks = f"Error prevented compatibility check: {error_msg}"
        
        return result
    
    def _analyze_nuget_package(self, package_name: str, version: str) -> dict:
        """Analyze NuGet package for RIDs and platform-specific assets."""
        analysis = {
            'has_arm64_rids': False,
            'has_platform_specific_assets': False,
            'supported_architectures': set(),
            'is_framework_dependent': True,
            'rids_found': [],
            'asset_analysis': {}
        }
        
        try:
            # Get package manifest from NuGet API
            manifest_analysis = self._get_nuget_package_manifest(package_name, version)
            analysis.update(manifest_analysis)
            
            # Get package assets and RID information
            assets_analysis = self._get_nuget_package_assets(package_name, version)
            analysis.update(assets_analysis)
            
        except Exception as e:
            # If analysis fails, fall back to basic detection
            pass
        
        # Convert set to list for JSON serialization
        analysis['supported_architectures'] = list(analysis['supported_architectures'])
        
        return analysis
    
    def _get_nuget_package_manifest(self, package_name: str, version: str) -> dict:
        """Get NuGet package manifest to analyze RIDs and dependencies."""
        analysis = {
            'has_arm64_rids': False,
            'has_platform_specific_assets': False,
            'supported_architectures': set(),
            'is_framework_dependent': True,
            'rids_found': []
        }
        
        try:
            # Get package manifest from NuGet API
            manifest_url = f"https://api.nuget.org/v3-flatcontainer/{package_name.lower()}/{version.lower()}/{package_name.lower()}.nuspec"
            
            response = requests.get(manifest_url, timeout=5)
            if response.status_code == 200:
                # Parse the nuspec XML
                root = ET.fromstring(response.text)
                
                # Look for runtime dependencies and RIDs
                for elem in root.iter():
                    if 'runtime' in elem.tag.lower() or 'rid' in elem.tag.lower():
                        rid = elem.get('rid', '') or elem.text or ''
                        if rid:
                            analysis['rids_found'].append(rid)
                            
                            # Check for ARM64 RIDs
                            arm64_rids = [
                                'win-arm64', 'linux-arm64', 'osx-arm64',
                                'win10-arm64', 'win11-arm64'
                            ]
                            
                            if any(arm_rid in rid.lower() for arm_rid in arm64_rids):
                                analysis['has_arm64_rids'] = True
                                analysis['supported_architectures'].add('arm64')
                            
                            # Check for other architectures
                            if 'x64' in rid or 'x86_64' in rid:
                                analysis['supported_architectures'].add('x64')
                            elif 'x86' in rid:
                                analysis['supported_architectures'].add('x86')
                            
                            # If RIDs are present, it's platform-specific
                            if rid.strip():
                                analysis['has_platform_specific_assets'] = True
                                analysis['is_framework_dependent'] = False
            
        except Exception:
            pass
        
        return analysis
    
    def _get_nuget_package_assets(self, package_name: str, version: str) -> dict:
        """Get NuGet package assets to verify platform-specific content."""
        analysis = {
            'has_platform_specific_assets': False,
            'supported_architectures': set(),
            'asset_analysis': {}
        }
        
        try:
            # Try to get package content information
            # Note: NuGet API doesn't directly expose file listings, but we can infer from package structure
            
            # Check for runtime-specific folders in package
            package_url = f"https://api.nuget.org/v3-flatcontainer/{package_name.lower()}/{version.lower()}/{package_name.lower()}.{version.lower()}.nupkg"
            
            # Make HEAD request to check if package exists and get metadata
            response = requests.head(package_url, timeout=5)
            
            if response.status_code == 200:
                content_length = response.headers.get('content-length')
                if content_length:
                    package_size = int(content_length)
                    analysis['asset_analysis']['package_size_bytes'] = package_size
                    
                    # Heuristic: Larger packages might contain native assets
                    if package_size > 1000000:  # > 1MB
                        analysis['has_platform_specific_assets'] = True
            
            # Alternative: Check NuGet Gallery API for more detailed package info
            gallery_url = f"https://api.nuget.org/v3/registration5-gz-semver2/{package_name.lower()}/{version.lower()}.json"
            
            try:
                gallery_response = requests.get(gallery_url, timeout=5)
                if gallery_response.status_code == 200:
                    gallery_data = gallery_response.json()
                    
                    # Look for runtime dependencies in catalog entry
                    catalog_entry = gallery_data.get('catalogEntry', {})
                    dependencies = catalog_entry.get('dependencyGroups', [])
                    
                    for dep_group in dependencies:
                        target_framework = dep_group.get('targetFramework', '')
                        
                        # Check for platform-specific target frameworks
                        platform_frameworks = [
                            'win-', 'linux-', 'osx-', 'android-', 'ios-',
                            'net5.0-windows', 'net6.0-windows', 'net7.0-windows'
                        ]
                        
                        if any(platform in target_framework.lower() for platform in platform_frameworks):
                            analysis['has_platform_specific_assets'] = True
                            
                            # Extract architecture info from framework
                            if 'arm64' in target_framework.lower():
                                analysis['supported_architectures'].add('arm64')
                            elif 'x64' in target_framework.lower():
                                analysis['supported_architectures'].add('x64')
                            elif 'x86' in target_framework.lower():
                                analysis['supported_architectures'].add('x86')
            
            except Exception:
                pass
        
        except Exception:
            pass
        
        return analysis    

    def _determine_dotnet_compatibility(self, package_name: str) -> str:
        """Determine .NET package ARM64 compatibility using enhanced metadata analysis."""
        
        # Known compatible Microsoft packages (whitelist approach)
        microsoft_packages = {
            # Core Microsoft packages
            'microsoft.netcore.app', 'microsoft.aspnetcore.app', 'microsoft.windowsdesktop.app',
            'microsoft.extensions.hosting', 'microsoft.extensions.dependencyinjection',
            'microsoft.extensions.configuration', 'microsoft.extensions.logging',
            'microsoft.extensions.options', 'microsoft.extensions.caching.memory',
            'microsoft.entityframeworkcore', 'microsoft.entityframeworkcore.sqlserver',
            'microsoft.entityframeworkcore.sqlite', 'microsoft.entityframeworkcore.inmemory',
            'microsoft.aspnetcore.mvc', 'microsoft.aspnetcore.authentication',
            'microsoft.aspnetcore.authorization', 'microsoft.aspnetcore.cors',
            'microsoft.aspnetcore.routing', 'microsoft.aspnetcore.signalr',
            'microsoft.data.sqlclient', 'microsoft.data.sqlite',
            'microsoft.bcl.asyncinterfaces', 'microsoft.bcl.hashcode',
            
            # Testing frameworks
            'microsoft.testplatform', 'microsoft.testplatform.testhost',
            'mstest.testframework', 'mstest.testadapter',
            
            # Popular third-party packages known to be compatible
            'newtonsoft.json', 'automapper', 'fluentvalidation',
            'serilog', 'serilog.sinks.console', 'serilog.sinks.file',
            'nlog', 'log4net', 'castle.core', 'moq',
            'xunit', 'xunit.runner.visualstudio', 'xunit.extensibility.core',
            'nunit', 'nunit3testadapter', 'coverlet.collector',
            'polly', 'mediatr', 'hangfire.core', 'quartz',
            'stackexchange.redis', 'mongodb.driver', 'npgsql',
            'swashbuckle.aspnetcore', 'identitymodel', 'jwt',
            'system.text.json', 'system.memory', 'system.threading.tasks.extensions'
        }
        
        package_lower = package_name.lower()
        
        # Check whitelist first
        if package_lower in microsoft_packages:
            return 'Compatible'
        
        # Enhanced metadata-based inference
        try:
            # Get the latest version for analysis
            url = f"https://api.nuget.org/v3-flatcontainer/{package_lower}/index.json"
            response_data = self.network.make_request_with_backoff(url, max_retries=2, timeout=3)
            data = json.loads(response_data)
            
            versions = data.get('versions', [])
            if not versions:
                return 'Manual Verification Required'
            
            latest_version = versions[-1]
            
            # Analyze package metadata for compatibility indicators
            compatibility_score = self._analyze_package_metadata(package_name, latest_version)
            
            # Make compatibility decision based on analysis
            if compatibility_score >= 0.8:
                return 'Compatible'
            elif compatibility_score >= 0.6:
                return 'Likely Compatible'
            elif compatibility_score >= 0.3:
                return 'Likely Incompatible'
            else:
                return 'Manual Verification Required'
                
        except Exception:
            # If analysis fails, require manual verification
            return 'Manual Verification Required'
    
    def _analyze_package_metadata(self, package_name: str, version: str) -> float:
        """Analyze package metadata to determine ARM64 compatibility score (0.0 to 1.0)."""
        score = 0.0
        
        try:
            # Get detailed package information from NuGet Gallery API
            gallery_url = f"https://api.nuget.org/v3/registration5-gz-semver2/{package_name.lower()}/{version.lower()}.json"
            
            response = requests.get(gallery_url, timeout=3)
            if response.status_code != 200:
                return 0.0
            
            package_data = response.json()
            catalog_entry = package_data.get('catalogEntry', {})
            
            # Factor 1: Target Framework Analysis (40% weight)
            framework_score = self._analyze_target_frameworks(catalog_entry)
            score += framework_score * 0.4
            
            # Factor 2: Dependency Analysis (30% weight)
            dependency_score = self._analyze_dependencies(catalog_entry)
            score += dependency_score * 0.3
            
            # Factor 3: Package Characteristics (20% weight)
            characteristics_score = self._analyze_package_characteristics(catalog_entry, package_name)
            score += characteristics_score * 0.2
            
            # Factor 4: Runtime Identifier Analysis (10% weight)
            rid_score = self._analyze_runtime_identifiers(package_name, version)
            score += rid_score * 0.1
            
        except Exception:
            # If analysis fails, return neutral score
            return 0.0
        
        return min(score, 1.0)  # Cap at 1.0
    
    def _analyze_target_frameworks(self, catalog_entry: dict) -> float:
        """Analyze target frameworks for ARM64 compatibility indicators."""
        dependency_groups = catalog_entry.get('dependencyGroups', [])
        
        if not dependency_groups:
            return 0.5  # Neutral if no framework info
        
        framework_scores = []
        
        for group in dependency_groups:
            target_framework = group.get('targetFramework', '').lower()
            
            # Modern .NET frameworks are ARM64 compatible
            if any(fw in target_framework for fw in [
                'net5.0', 'net6.0', 'net7.0', 'net8.0', 'net9.0',
                'netcoreapp3.0', 'netcoreapp3.1'
            ]):
                framework_scores.append(1.0)
            
            # .NET Standard is generally compatible
            elif 'netstandard' in target_framework:
                if any(ver in target_framework for ver in ['2.0', '2.1']):
                    framework_scores.append(0.9)
                else:
                    framework_scores.append(0.7)
            
            # Older .NET Framework versions are less likely to be ARM64 compatible
            elif 'net4' in target_framework:
                if any(ver in target_framework for ver in ['net48', 'net472']):
                    framework_scores.append(0.6)
                else:
                    framework_scores.append(0.3)
            
            # Platform-specific frameworks
            elif any(platform in target_framework for platform in ['win-', 'linux-', 'osx-']):
                if 'arm64' in target_framework:
                    framework_scores.append(1.0)
                elif any(arch in target_framework for arch in ['x64', 'x86']):
                    framework_scores.append(0.4)  # Platform-specific but not ARM64
                else:
                    framework_scores.append(0.5)
            
            else:
                framework_scores.append(0.5)  # Unknown framework
        
        return max(framework_scores) if framework_scores else 0.5
    
    def _analyze_dependencies(self, catalog_entry: dict) -> float:
        """Analyze package dependencies for ARM64 compatibility indicators."""
        dependency_groups = catalog_entry.get('dependencyGroups', [])
        
        if not dependency_groups:
            return 0.8  # No dependencies is generally good for compatibility
        
        total_deps = 0
        compatible_deps = 0
        
        for group in dependency_groups:
            dependencies = group.get('dependencies', [])
            
            for dep in dependencies:
                dep_id = dep.get('id', '').lower()
                total_deps += 1
                
                # Check if dependency is known to be compatible
                if any(known_dep in dep_id for known_dep in [
                    'microsoft.', 'system.', 'newtonsoft.json',
                    'automapper', 'serilog', 'nlog', 'xunit', 'nunit'
                ]):
                    compatible_deps += 1
                
                # Native or platform-specific dependencies are concerning
                elif any(native_indicator in dep_id for native_indicator in [
                    'native', 'win32', 'interop', 'pinvoke'
                ]):
                    compatible_deps -= 0.5  # Penalty for native dependencies
        
        if total_deps == 0:
            return 0.8
        
        compatibility_ratio = max(0, compatible_deps / total_deps)
        return min(compatibility_ratio, 1.0)
    
    def _analyze_package_characteristics(self, catalog_entry: dict, package_name: str) -> float:
        """Analyze package characteristics for ARM64 compatibility indicators."""
        score = 0.5  # Start with neutral score
        
        # Package name analysis
        package_lower = package_name.lower()
        
        # Positive indicators
        if any(indicator in package_lower for indicator in [
            'core', 'standard', 'portable', 'cross', 'multi'
        ]):
            score += 0.2
        
        # Microsoft packages are generally compatible
        if package_lower.startswith('microsoft.') or package_lower.startswith('system.'):
            score += 0.3
        
        # Negative indicators
        if any(indicator in package_lower for indicator in [
            'win32', 'windows', 'native', 'interop', 'pinvoke', 'com'
        ]):
            score -= 0.3
        
        # Package metadata analysis
        description = catalog_entry.get('description', '').lower()
        
        if description:
            # Positive description indicators
            if any(indicator in description for indicator in [
                'cross-platform', 'portable', '.net standard', '.net core',
                'multi-platform', 'platform-independent'
            ]):
                score += 0.2
            
            # Negative description indicators
            if any(indicator in description for indicator in [
                'windows only', 'win32', 'native code', 'platform-specific',
                'x86 only', 'x64 only'
            ]):
                score -= 0.3
        
        return max(0.0, min(score, 1.0))
    
    def _analyze_runtime_identifiers(self, package_name: str, version: str) -> float:
        """Analyze runtime identifiers for explicit ARM64 support."""
        try:
            # Try to get package manifest for RID analysis
            manifest_url = f"https://api.nuget.org/v3-flatcontainer/{package_name.lower()}/{version.lower()}/{package_name.lower()}.nuspec"
            
            response = requests.get(manifest_url, timeout=3)
            if response.status_code != 200:
                return 0.5  # Neutral if can't get manifest
            
            manifest_content = response.text.lower()
            
            # Look for ARM64 RIDs
            arm64_rids = [
                'win-arm64', 'linux-arm64', 'osx-arm64',
                'win10-arm64', 'win11-arm64'
            ]
            
            if any(rid in manifest_content for rid in arm64_rids):
                return 1.0  # Explicit ARM64 support
            
            # Look for any RIDs (indicates platform-specific package)
            x64_rids = ['win-x64', 'linux-x64', 'osx-x64']
            x86_rids = ['win-x86', 'linux-x86']
            
            has_x64_rids = any(rid in manifest_content for rid in x64_rids)
            has_x86_rids = any(rid in manifest_content for rid in x86_rids)
            
            if has_x64_rids and not has_x86_rids:
                return 0.7  # Has x64 but not x86, might support ARM64
            elif has_x86_rids:
                return 0.3  # Has x86, less likely to support ARM64
            else:
                return 0.5  # No specific RIDs found
        
        except Exception:
            return 0.5  # Neutral if analysis fails