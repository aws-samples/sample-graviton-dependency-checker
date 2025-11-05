# Graviton Dependency Checker (GDC)

Graviton Dependency Checker (GDC) is a static analyser that retrieves metadata from dependency registries and determines arm64 compatibility.

- **Multi-language support**:
  - **Python**: Pinned version checking, PEP 427 wheel tag parsing, binary dependency detection
  - **Node.js**: Prebuilt ARM64 binary verification, node-pre-gyp path analysis, GitHub releases checking
  - **Java**: JAR content inspection, architecture-specific classifier detection, Maven Central artifact analysis
  - **.NET**: Enhanced metadata analysis, intelligent compatibility scoring, multi-API NuGet integration with RID detection
  - **Go**: Module proxy integration, CGO detection, standard library identification, pure Go package analysis
- **Registry integration**: Queries PyPI, npm, Maven Central, NuGet, and Go module proxy APIs with comprehensive metadata extraction
- **Detailed reporting**: Generates CSV reports with compatibility status and version-specific information
- **Network resilience**: Handles API timeouts and errors with exponential backoff and retry logic

## Pre-requisites

- Python 3.10+
- Firewall allows access to PyPI, npm, Maven Central, NuGet, and Go module proxy APIs

## Using GDC as a CLI Tool

### Setup

1. Clone this repository
2. Run the setup script:
   ```bash
   # Linux/macOS
   ./setup-venv.sh
   
   # Windows
   setup-venv.bat
   ```

### Usage

1. Activate the virtual environment:
   ```bash
   # Linux/macOS
   source venv/bin/activate
   
   # Windows
   venv\Scripts\activate.bat
   ```

2. After activating the virtual environment:
   ```bash
   gdc <path to dependency file>

   # Examples
   gdc examples/requirements.txt
   gdc examples/package.json  
   gdc examples/pom.xml
   gdc examples/build.gradle
   gdc examples/Project.csproj
   gdc examples/go.mod
   ```

### Output

The script generates a CSV file with the following columns:

- `name`: Package name
- `programming_language`: Either "python", "nodejs", "java", "dotnet", or "golang"
- `current_version`: Version from input file
- `status`: Compatibility status
- `latest_version`: Latest version available
- `remarks`: Error message or additional notes if applicable

### Example Files

The `examples` folder contains sample dependency files for testing:

- `requirements.txt` - Python
- `package.json` - Node.js
- `pom.xml` - Java (Maven)
- `build.gradle` - Java (Gradle)
- `go.mod` - Go
- `Project.csproj` - .NET

## Using GDC as an MCP Server

GDC includes a Model Context Protocol (MCP) server that provides ARM64 compatibility check as MCP tools.

- **check_arm64_compatibility**: Analyze ARM64 compatibility for dependency files
- **check_single_package**: Check compatibility for individual packages

### Setup

1. Build the Docker image:
   ```bash
   docker build -t gdc-mcp-server .
   ```

2. Configure MCP Client:

   ```json
   {
   "mcpServers": {
      "gdc": {
         "command": "docker",
         "args": ["run", "-i", "--rm", "gdc-mcp-server"],
         "description": "Graviton Dependency Checker",
         "disabled": false,
         "autoApprove": [
         "check_arm64_compatibility",
         "check_single_package"
         ]
      }
   }
   }
   ```

### Usage

Use the following prompt (or something similar) in your MCP client: `Are the dependencies compatible with Graviton?`

### Example Result

![Amazon Q and GDC MCP Server](docs/amazon-q-and-gdc-mcp-server.png "Amazon Q and GDC MCP Server")

## Manual Verification Process

When GDC reports "Manual Verification Required" for packages, follow this process:

### 1. Check Package Documentation
- Look for ARM64/AArch64 support statements in README or documentation
- Check release notes for architecture mentions

### 2. Verify on ARM64 Platform
- Deploy to ARM64 test environment
- Run comprehensive test suite
- Monitor for architecture-specific runtime issues
- Test performance and functionality

### 3. Community and Maintainer Resources
- Check GitHub issues for ARM64 compatibility reports
- Look for community ARM64 testing results
- Contact package maintainers for official ARM64 support status
- Review package download statistics for ARM64 platforms

### 4. Update Local Knowledge Base
- Document verification results for team reference
- Add verified packages to internal compatibility lists

## How GDC works

### Python
GDC provides comprehensive Python package analysis with advanced wheel parsing and binary dependency detection:

1. **Extracts package names** from requirements.txt, handling various version specifiers (`==`, `>=`, `~=`, etc.)
2. **Queries PyPI API** at `https://pypi.org/pypi/{package}/json` for each package
3. **Handles pinned versions**: Checks specific versions when pinned (==1.2.3) instead of just latest
4. **Advanced wheel tag parsing**: Implements PEP 427 wheel naming convention to properly parse:
   - Platform tags: `macosx_11_0_arm64`, `linux_aarch64`, `win_arm64`
   - ABI tags: `none`, `abi3`, `cp39m`
   - Python tags: `py3`, `cp39`, `pp38`
5. **Binary dependency detection**: Analyzes multiple indicators:
   - Package descriptions for keywords like 'C extension', 'Cython', 'native'
   - Distribution types (source vs binary wheels)
   - Dependencies on binary packages (numpy, scipy, etc.)
6. **Categories**:
   - **Compatible (ARM64 wheels available)**: Native ARM64 wheels confirmed for the specific version
   - **Compatible (Pure Python)**: Universal wheels with no binary dependencies
   - **Manual Verification Required (Pure Python with optional binary deps - verify ARM64 support)**: Pure Python with optional native components requiring verification
   - **Manual Verification Required (Source distribution - verify compilation on ARM64)**: Source code requiring compilation verification on ARM64
   - **Potentially Incompatible (Source-only with binary dependencies)**: Requires compilation of native code
   - **Potentially Incompatible (No compatible distributions)**: No suitable distributions found

### Node.js
GDC performs deep analysis of npm packages including prebuilt binary verification:

1. **Extracts dependencies** from both `dependencies` and `devDependencies` sections
2. **Queries npm registry** at `https://registry.npmjs.org/{package}` for package metadata
3. **Detects native code indicators**:
   - Presence of `binding.gyp` files (node-gyp builds)
   - Build scripts in package.json (`install`, `preinstall`, `postinstall`)
   - Dependencies on native build tools (`node-gyp`, `prebuild`, `prebuild-install`)
4. **Verifies prebuilt ARM64 binaries**:
   - Analyzes node-pre-gyp configuration and binary paths
   - Checks GitHub releases for ARM64 assets
   - Validates binary availability via HEAD requests
5. **Checks platform restrictions** in package metadata for CPU/OS limitations
6. **Categories**:
   - **Compatible (Pure JavaScript)**: No native code detected
   - **Compatible (Prebuilt ARM64 binaries available)**: Native code with confirmed ARM64 binaries
   - **Manual Verification Required (Native code - verify ARM64 compilation)**: Native code requiring manual ARM64 verification
   - **Potentially Incompatible (CPU/OS restrictions)**: Explicit platform restrictions

### Java
GDC provides advanced Java package analysis with JAR inspection and classifier detection:

1. **Parses XML/Gradle syntax** to extract `groupId:artifactId` dependencies
2. **Queries Maven Central API** at `https://search.maven.org/solrsearch/select` for package information
3. **Checks architecture-specific classifiers**:
   - Searches for ARM64 classifiers: `linux-aarch64`, `osx-aarch64`, `darwin-aarch64`
   - Identifies native classifiers: `natives-`, `native-`, `jni-`
   - Extracts architecture information from classifier names
4. **JAR content analysis**:
   - Inspects JAR size and structure for native library indicators
   - Uses heuristics to identify packages with native dependencies
   - Analyzes package names for JNI/native patterns
5. **Categories**:
   - **Compatible (Pure Java bytecode)**: Standard platform-independent bytecode (only for explicitly verified packages)
   - **Compatible (Known ARM64-compatible native library)**: Explicitly verified ARM64-compatible native libraries
   - **Manual Verification Required (Native libraries - verify ARM64 support)**: Native libraries requiring ARM64 verification
   - **Manual Verification Required (Enterprise package - verify ARM64 support)**: Enterprise packages requiring verification
   - **Manual Verification Required (Unknown package - verify ARM64 compatibility)**: Unknown packages requiring verification
   - **Potentially Incompatible (Native libraries without ARM64 support)**: Native code without ARM64 artifacts

### .NET
GDC implements .NET package analysis with intelligent metadata inference:

1. **Parses project files** (.csproj, .fsproj, .vbproj) to extract PackageReference elements
2. **Multi-layered NuGet API analysis**:
   - Package index API: `https://api.nuget.org/v3-flatcontainer/{package}/index.json`
   - Gallery API: `https://api.nuget.org/v3/registration5-gz-semver2/{package}/{version}.json`
   - Package manifest: `https://api.nuget.org/v3-flatcontainer/{package}/{version}/{package}.nuspec`
3. **Compatibility assessment**:
   - **Whitelist verification**: Explicit list of verified ARM64-compatible packages
   - **Metadata analysis**: Target framework analysis, dependency compatibility scoring
   - **Runtime identifier detection**: Explicit ARM64 RID support verification
   - **Package characteristics analysis**: Name patterns, descriptions, and platform indicators
4. **Intelligent scoring system** (0.0-1.0 compatibility confidence):
   - **Target frameworks** (40% weight): Modern .NET (5.0+), .NET Standard compatibility
   - **Dependencies** (30% weight): Known compatible dependencies vs. native/platform-specific ones
   - **Package characteristics** (20% weight): Cross-platform indicators, Microsoft packages
   - **Runtime identifiers** (10% weight): Explicit ARM64 RID support detection
5. **Categories**:
   - **Compatible**: Whitelist verified or high confidence (≥0.8) metadata analysis
   - **Likely Compatible**: Good confidence (≥0.6) based on modern frameworks and dependencies
   - **Likely Incompatible**: Low confidence (≥0.3) due to platform-specific indicators
   - **Manual Verification Required**: Insufficient metadata or analysis failures

### Go
GDC provides intelligent Go module analysis with proxy integration and CGO detection:

1. **Parses Go module files** (go.mod, go.sum) to extract module dependencies and versions
2. **Queries Go module proxy** at multiple endpoints (`proxy.golang.org`, `goproxy.io`, `goproxy.cn`) for module metadata
3. **Standard library identification**:
   - Recognizes Go standard library packages as fully ARM64 compatible
   - Identifies stdlib patterns: no domain names, `cmd/` prefix, common stdlib packages
4. **CGO and native dependency detection**:
   - Maintains database of known CGO-dependent packages (database drivers, crypto libraries)
   - Analyzes package names for native code indicators (`sqlite`, `mysql`, `crypto`)
   - Identifies packages that may use architecture-specific optimizations
5. **Architecture-specific pattern detection**:
   - Scans package names for x86-specific indicators (`x86`, `amd64`, `intel`, `sse`, `avx`)
   - Detects CPU feature detection libraries (`cpuid`, `cpu-features`)
   - Identifies assembly code packages (`asm`, `assembly`, `simd`)
6. **Known package database**:
   - Maintains curated list of popular ARM64-compatible Go packages
   - Tracks packages with known ARM64 compatibility issues
   - Provides special handling for major ecosystem packages (Gin, Cobra, GORM, etc.)
7. **Categories**:
   - **Compatible (Go standard library)**: Go standard library packages (fully ARM64 compatible)
   - **Compatible (Pure Go package)**: Pure Go code with no native dependencies (only for explicitly verified packages)
   - **Compatible (Known ARM64-compatible package)**: Explicitly verified ARM64-compatible packages
   - **Manual Verification Required (CGO package - verify native dependencies)**: CGO packages requiring native dependency verification
   - **Manual Verification Required (Database driver - verify CGO ARM64 support)**: Database drivers requiring CGO ARM64 verification
   - **Manual Verification Required (Crypto/compression - verify ARM64 optimizations)**: Crypto/compression packages requiring ARM64 optimization verification
   - **Manual Verification Required (Popular Go package - verify ARM64 support)**: Popular packages requiring manual verification
   - **Manual Verification Required (Unknown Go package pattern)**: Unknown packages requiring verification
   - **Potentially Incompatible (Architecture-specific package name)**: x86-specific naming patterns
   - **Potentially Incompatible (CPU feature detection - may be x86-specific)**: CPU detection libraries
   - **Potentially Incompatible (Assembly code - architecture-specific)**: Architecture-specific assembly code
   - **Potentially Incompatible (Known issues with ARM64)**: Known ARM64 compatibility issues

## Development

For development information, see [DEVELOPMENT.md](DEVELOPMENT.md).