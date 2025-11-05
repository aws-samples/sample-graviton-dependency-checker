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
Java package compatibility checker for Graviton Dependency Checker (GDC)
"""

import json
import re
import requests
try:
    from defusedxml.ElementTree import parse as ET_parse
    from defusedxml import ElementTree as ET
except ImportError:
    print("Error: defusedxml is required for secure XML parsing.")
    print("Please install it with: pip install defusedxml")
    import sys
    sys.exit(1)

from typing import Dict, List, Tuple
from .base import BasePackageChecker, PackageResult


class JavaPackageChecker(BasePackageChecker):
    """Java package compatibility checker for Maven and Gradle projects."""
    
    @property
    def programming_language(self) -> str:
        return 'java'
    
    def parse_dependencies(self, file_path: str) -> List[Tuple[str, str]]:
        """Parse Maven pom.xml or Gradle build.gradle files."""
        if file_path.endswith('pom.xml') or file_path.endswith('.xml'):
            return self._parse_maven_pom(file_path)
        elif file_path.endswith(('build.gradle', 'build.gradle.kts')) or file_path.endswith('.gradle'):
            return self._parse_gradle_build(file_path)
        else:
            raise ValueError(f"Unsupported Java build file: {file_path}")
    
    def _parse_maven_pom(self, pom_file: str) -> List[Tuple[str, str]]:
        """Parse Maven pom.xml and extract dependency information."""
        packages = []
        
        try:
            tree = ET_parse(pom_file)
            root = tree.getroot()
            
            # Handle XML namespaces - extract namespace from root tag
            namespace = {}
            if root.tag.startswith('{'):
                namespace_uri = root.tag.split('}')[0][1:]
                namespace = {'maven': namespace_uri}
            
            # Find dependencies with and without namespace
            if namespace:
                dependencies = root.findall('.//maven:dependency', namespace)
            else:
                dependencies = root.findall('.//dependency')
            
            # If no dependencies found with namespace, try without
            if not dependencies:
                dependencies = root.findall('.//dependency')
            
            for dep in dependencies:
                # Try with namespace first, then without
                if namespace:
                    group_id_elem = dep.find('maven:groupId', namespace)
                    artifact_id_elem = dep.find('maven:artifactId', namespace)
                    version_elem = dep.find('maven:version', namespace)
                    scope_elem = dep.find('maven:scope', namespace)
                else:
                    group_id_elem = None
                    artifact_id_elem = None
                    version_elem = None
                    scope_elem = None
                
                # Fallback to no namespace
                if group_id_elem is None:
                    group_id_elem = dep.find('groupId')
                if artifact_id_elem is None:
                    artifact_id_elem = dep.find('artifactId')
                if version_elem is None:
                    version_elem = dep.find('version')
                if scope_elem is None:
                    scope_elem = dep.find('scope')
                
                if group_id_elem is not None and artifact_id_elem is not None:
                    group_id = group_id_elem.text
                    artifact_id = artifact_id_elem.text
                    version = version_elem.text if version_elem is not None else "unknown"
                    scope = scope_elem.text if scope_elem is not None else "compile"
                    
                    # Skip test dependencies for main compatibility check
                    if scope != 'test':
                        package_name = f"{group_id}:{artifact_id}"
                        packages.append((package_name, version))
        
        except ET.ParseError as e:
            print(f"Error parsing XML in {pom_file}: {e}")
            raise
        except FileNotFoundError:
            print(f"Error: {pom_file} not found")
            raise
        
        return packages
    
    def _parse_gradle_build(self, gradle_file: str) -> List[Tuple[str, str]]:
        """Parse Gradle build.gradle and extract dependency information."""
        packages = []
        
        try:
            with open(gradle_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Extract dependencies block - handle nested braces better
            dependencies_start = content.find('dependencies {')
            if dependencies_start == -1:
                return packages
            
            # Find the matching closing brace
            brace_count = 0
            start_pos = dependencies_start + len('dependencies {')
            end_pos = start_pos
            
            for i, char in enumerate(content[start_pos:], start_pos):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    if brace_count == 0:
                        end_pos = i
                        break
                    brace_count -= 1
            
            dependencies_block = content[start_pos:end_pos]
            
            # Match dependency declarations with more precise patterns
            # Pattern 1: implementation 'group:artifact:version'
            pattern1 = r"(?:implementation|api|compile|runtime|runtimeOnly|compileOnly|developmentOnly|annotationProcessor)\s+['\"]([^:'\"\s]+):([^:'\"\s]+):([^'\"]+)['\"]"
            
            # Pattern 2: testImplementation (skip these for main compatibility)
            # Pattern 3: implementation group: 'group', name: 'artifact', version: 'version'
            pattern3 = r"(?:implementation|api|compile|runtime|runtimeOnly|compileOnly|developmentOnly|annotationProcessor)\s+group:\s*['\"]([^'\"]+)['\"],\s*name:\s*['\"]([^'\"]+)['\"],\s*version:\s*['\"]([^'\"]+)['\"]"
            
            # Apply patterns
            for pattern in [pattern1, pattern3]:
                matches = re.findall(pattern, dependencies_block, re.MULTILINE)
                for match in matches:
                    group_id, artifact_id, version = match
                    package_name = f"{group_id}:{artifact_id}"
                    packages.append((package_name, version))
            
            # Remove duplicates while preserving order
            seen = set()
            unique_packages = []
            for pkg in packages:
                if pkg[0] not in seen:
                    seen.add(pkg[0])
                    unique_packages.append(pkg)
            
            packages = unique_packages
        
        except FileNotFoundError:
            print(f"Error: {gradle_file} not found")
            raise
        
        return packages
    
    def check_package_compatibility(self, package_name: str, current_version: str = "") -> PackageResult:
        """Check if a Java package has ARM64 support using fast heuristic-based approach."""
        result = PackageResult(
            name=package_name,
            current_version=current_version,
            latest_version=current_version or 'Unknown',
            status='Unknown'
        )
        
        # Parse group:artifact format
        if ':' not in package_name:
            result.status = 'Invalid Format'
            result.remarks = 'Package name should be in group:artifact format'
            return result
        
        group_id, artifact_id = package_name.split(':', 1)
        
        # STEP 1: Try to get latest version information from Maven Central
        try:
            version_info = self._get_latest_version_info(group_id, artifact_id)
            
            if version_info:
                result.latest_version = version_info.get('latest_version', 'Unknown')
                
                # Add version comparison if current version is specified
                if current_version and result.latest_version != 'Unknown':
                    if current_version != result.latest_version:
                        result.remarks = f"Newer version available: {result.latest_version}"
            else:
                result.status = 'Package Not Found'
                result.remarks = f"Package '{package_name}' not found on Maven Central"
                return result
                
        except Exception as e:
            # If version fetching fails, we'll still try to classify the package
            result.remarks = f"Version check failed: {str(e)}"
        
        # STEP 2: Determine compatibility status
        # First try fast offline classification
        offline_result = self._classify_package_offline(package_name, group_id, artifact_id)
        if offline_result:
            result.status = offline_result
        else:
            # Fallback to heuristic-based classification
            result.status = self._classify_package_heuristic(package_name, group_id, artifact_id)
        
        return result
    
    def _get_latest_version_info(self, group_id: str, artifact_id: str) -> dict:
        """Get latest version information from Maven Central with multiple API fallbacks."""
        
        # Method 1: Maven Metadata XML (Most Accurate - Primary)
        try:
            # Construct metadata URL
            group_path = group_id.replace('.', '/')
            metadata_url = f"https://repo1.maven.org/maven2/{group_path}/{artifact_id}/maven-metadata.xml"
            
            response = requests.get(metadata_url, timeout=3)
            if response.status_code == 200:
                # Parse XML to get latest version
                root = ET.fromstring(response.text)
                
                # Look for <latest> tag first
                latest_elem = root.find('.//latest')
                if latest_elem is not None and latest_elem.text:
                    return {
                        'latest_version': latest_elem.text,
                        'source': 'maven-metadata-xml'
                    }
                
                # Fallback to <release> tag
                release_elem = root.find('.//release')
                if release_elem is not None and release_elem.text:
                    return {
                        'latest_version': release_elem.text,
                        'source': 'maven-metadata-xml-release'
                    }
                
                # Last resort: get all versions and pick the last one
                versions_elem = root.find('.//versions')
                if versions_elem is not None:
                    versions = [v.text for v in versions_elem.findall('version') if v.text]
                    if versions:
                        # Sort versions properly and get the latest
                        sorted_versions = sorted(versions, key=self._version_sort_key, reverse=True)
                        return {
                            'latest_version': sorted_versions[0],
                            'source': 'maven-metadata-xml-sorted'
                        }
        except Exception:
            pass
        
        # Method 2: Maven Central Search API (Fallback)
        try:
            url = f"https://search.maven.org/solrsearch/select?q=g:{group_id}+AND+a:{artifact_id}&rows=1&wt=json"
            response_data = self.network.make_request_with_backoff(url, max_retries=1, timeout=3)
            data = json.loads(response_data)
            
            if data['response']['numFound'] > 0:
                doc = data['response']['docs'][0]
                return {
                    'latest_version': doc.get('latestVersion', 'Unknown'),
                    'timestamp': doc.get('timestamp', 0),
                    'version_count': data['response']['numFound'],
                    'source': 'maven-search-api'
                }
        except Exception:
            pass
        
        # Method 3: Maven Central GAV API (Last Resort)
        try:
            # Get all versions to find the latest
            url = f"https://search.maven.org/solrsearch/select?q=g:{group_id}+AND+a:{artifact_id}&core=gav&rows=50&wt=json"
            response_data = self.network.make_request_with_backoff(url, max_retries=1, timeout=3)
            data = json.loads(response_data)
            
            if data['response']['numFound'] > 0:
                # Sort versions to get the latest
                versions = [doc.get('v', '') for doc in data['response']['docs']]
                versions = [v for v in versions if v]  # Remove empty versions
                
                if versions:
                    # Sort versions properly and get the latest
                    sorted_versions = sorted(versions, key=self._version_sort_key, reverse=True)
                    return {
                        'latest_version': sorted_versions[0],
                        'version_count': len(versions),
                        'all_versions': sorted_versions[:10],  # Keep first 10 for reference
                        'source': 'maven-gav-api'
                    }
        except Exception:
            pass
        
        return None  # All methods failed
    
    def _version_sort_key(self, version: str) -> tuple:
        """Create a sort key for version comparison (enhanced semantic versioning)."""
        try:
            # Handle common version patterns
            version_clean = version.strip()
            
            # Split version into numeric and non-numeric parts
            import re
            parts = re.split(r'[.-]', version_clean)
            sort_parts = []
            
            for part in parts:
                if not part:
                    continue
                    
                # Try to convert numeric parts to integers
                if part.isdigit():
                    sort_parts.append(int(part))
                else:
                    # Handle mixed alphanumeric parts (like "1.2.3-alpha1")
                    numeric_match = re.match(r'(\d+)', part)
                    if numeric_match:
                        # Extract numeric part
                        sort_parts.append(int(numeric_match.group(1)))
                        # Handle suffix
                        suffix = part[len(numeric_match.group(1)):]
                        if suffix:
                            sort_parts.append(self._get_suffix_priority(suffix))
                    else:
                        # Pure text part
                        sort_parts.append(self._get_suffix_priority(part))
            
            return tuple(sort_parts)
        except Exception:
            # Fallback to string comparison
            return (version,)
    
    def _get_suffix_priority(self, suffix: str) -> int:
        """Get priority value for version suffixes."""
        suffix_lower = suffix.lower()
        
        # Release versions (highest priority)
        if suffix_lower in ['release', 'final', 'ga', '']:
            return 1000000
        
        # Release candidates
        elif suffix_lower.startswith('rc'):
            try:
                rc_num = int(re.findall(r'\d+', suffix_lower)[0]) if re.findall(r'\d+', suffix_lower) else 0
                return 900000 + rc_num
            except:
                return 900000
        
        # Beta versions
        elif suffix_lower.startswith('beta') or suffix_lower.startswith('b'):
            try:
                beta_num = int(re.findall(r'\d+', suffix_lower)[0]) if re.findall(r'\d+', suffix_lower) else 0
                return 800000 + beta_num
            except:
                return 800000
        
        # Alpha versions
        elif suffix_lower.startswith('alpha') or suffix_lower.startswith('a'):
            try:
                alpha_num = int(re.findall(r'\d+', suffix_lower)[0]) if re.findall(r'\d+', suffix_lower) else 0
                return 700000 + alpha_num
            except:
                return 700000
        
        # Milestone versions
        elif suffix_lower.startswith('m') or 'milestone' in suffix_lower:
            try:
                m_num = int(re.findall(r'\d+', suffix_lower)[0]) if re.findall(r'\d+', suffix_lower) else 0
                return 600000 + m_num
            except:
                return 600000
        
        # Snapshot versions (lowest priority)
        elif 'snapshot' in suffix_lower:
            return 100000
        
        # Unknown suffixes - use hash for consistency
        else:
            return 500000 + (hash(suffix_lower) % 10000)
    
    def _classify_package_offline(self, package_name: str, group_id: str, artifact_id: str) -> str:
        """Ultra-fast offline classification using comprehensive package database."""
        package_lower = package_name.lower()
        
        # COMPREHENSIVE KNOWN PACKAGE DATABASE
        # This eliminates network requests for 90%+ of common Java packages
        
        # 1. PURE JAVA PACKAGES (100% compatible)
        pure_java_patterns = [
            # Spring Framework ecosystem
            'org.springframework', 'org.springframework.boot', 'org.springframework.security',
            'org.springframework.data', 'org.springframework.cloud', 'org.springframework.integration',
            
            # Apache Commons and other Apache projects
            'org.apache.commons', 'org.apache.httpcomponents', 'org.apache.logging.log4j',
            'org.apache.maven', 'org.apache.tomcat', 'org.apache.kafka',
            
            # Jackson JSON processing
            'com.fasterxml.jackson', 
            
            # Logging frameworks
            'ch.qos.logback', 'org.slf4j', 'log4j:log4j',
            
            # Testing frameworks
            'org.junit', 'org.mockito', 'org.testng', 'org.hamcrest',
            
            # Database drivers (pure Java)
            'org.postgresql:postgresql', 'com.h2database:h2', 'org.hsqldb:hsqldb',
            'mysql:mysql-connector-java', 'com.mysql:mysql-connector-j',
            
            # Utility libraries
            'com.google.guava:guava', 'org.apache.commons:commons-lang3',
            'org.apache.commons:commons-collections4', 'commons-io:commons-io',
            
            # Serialization
            'com.google.code.gson:gson', 'org.yaml:snakeyaml',
            
            # Validation
            'javax.validation:validation-api', 'org.hibernate.validator:hibernate-validator',
        ]
        
        for pattern in pure_java_patterns:
            if package_lower.startswith(pattern.lower()) or package_name == pattern:
                return 'Compatible (Pure Java bytecode)'
        
        # 2. KNOWN ARM64-COMPATIBLE NATIVE LIBRARIES
        arm64_native_compatible = {
            'net.java.dev.jna:jna': 'Compatible (Known ARM64-compatible native library)',
            'org.xerial:sqlite-jdbc': 'Compatible (Known ARM64-compatible native library)',
            'org.lz4:lz4-java': 'Compatible (Known ARM64-compatible native library)',
            'org.xerial.snappy:snappy-java': 'Compatible (Known ARM64-compatible native library)',
            'io.netty:netty-transport-native-epoll': 'Compatible (Known ARM64-compatible native library)',
            'org.rocksdb:rocksdbjni': 'Compatible (Known ARM64-compatible native library)',
            'com.github.luben:zstd-jni': 'Compatible (Known ARM64-compatible native library)',
        }
        
        if package_name in arm64_native_compatible:
            return arm64_native_compatible[package_name]
        
        # 3. NATIVE LIBRARIES REQUIRING VERIFICATION
        native_requiring_verification = [
            'io.netty:netty-transport-native', 'org.lwjgl', 'org.apache.hadoop',
            'org.apache.hbase', 'org.apache.cassandra', 'com.datastax.oss',
        ]
        
        for pattern in native_requiring_verification:
            if package_lower.startswith(pattern.lower()):
                return 'Manual Verification Required (Native libraries - verify ARM64 support)'
        
        # 4. POTENTIALLY PROBLEMATIC PACKAGES
        potentially_incompatible = [
            'com.sun.jna', 'org.bytedeco', 'org.opencv'  # Often have x86-specific builds
        ]
        
        for pattern in potentially_incompatible:
            if package_lower.startswith(pattern.lower()):
                return 'Potentially Incompatible (Native libraries without ARM64 support)'
        
        return None  # Unknown package, will need network check
    
    def _classify_package_heuristic(self, package_name: str, group_id: str, artifact_id: str) -> str:
        """Fast heuristic classification for packages not in offline database."""
        package_lower = package_name.lower()
        
        # Check for native library indicators in package name
        native_indicators = [
            'native', 'jni', 'lwjgl', 'opencv', 'leveldb', 'rocksdb',
            'hadoop', 'hbase', 'cassandra', 'netty-transport-native'
        ]
        
        has_native_indicators = any(indicator in package_lower for indicator in native_indicators)
        
        if has_native_indicators:
            return 'Manual Verification Required (Native libraries - verify ARM64 support)'
        
        # Check for enterprise/commercial packages (be conservative)
        enterprise_patterns = ['com.oracle', 'com.ibm', 'com.microsoft', 'com.amazon']
        if any(pattern in group_id.lower() for pattern in enterprise_patterns):
            return 'Manual Verification Required (Enterprise package - verify ARM64 support)'
        
        # Be conservative for unknown packages - require manual verification
        return 'Manual Verification Required (Unknown package - verify ARM64 compatibility)'
    
