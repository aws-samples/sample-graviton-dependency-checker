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
MCP Server for Graviton Dependency Checker (GDC)

This server provides MCP tools for checking ARM64 compatibility of dependencies
across Python, Node.js, Java, and .NET ecosystems.
"""

import asyncio
import json
import sys
import tempfile
import os
from pathlib import Path
from typing import Any, Sequence

from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequest,
    CallToolResult,
    ListToolsRequest,
    TextContent,
    Tool,
)

try:
    from . import GDCApplication, PythonPackageChecker, NodeJSPackageChecker, JavaPackageChecker, DotNetPackageChecker, GoPackageChecker
except ImportError as e:
    print(f"Error importing GDC modules: {e}", file=sys.stderr)
    sys.exit(1)

# Create the server instance
server = Server("gdc-mcp-server")

@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    """List available GDC tools."""
    return [
        Tool(
            name="check_arm64_compatibility",
            description="Check ARM64 compatibility for dependencies in a project file",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_content": {
                        "type": "string",
                        "description": "Content of the dependency file (requirements.txt, package.json, pom.xml, build.gradle, .csproj, or go.mod)"
                    },
                    "file_type": {
                        "type": "string",
                        "enum": ["python", "nodejs", "java", "dotnet", "golang", "auto"],
                        "description": "Type of dependency file. Use 'auto' to auto-detect based on content.",
                        "default": "auto"
                    },
                    "filename": {
                        "type": "string",
                        "description": "Original filename (helps with auto-detection)",
                        "default": "dependencies"
                    }
                },
                "required": ["file_content"]
            }
        ),
        Tool(
            name="check_single_package",
            description="Check ARM64 compatibility for a single package",
            inputSchema={
                "type": "object",
                "properties": {
                    "package_name": {
                        "type": "string",
                        "description": "Name of the package to check"
                    },
                    "programming_language": {
                        "type": "string",
                        "enum": ["python", "nodejs", "java", "dotnet", "golang"],
                        "description": "Programming language ecosystem"
                    },
                    "version_spec": {
                        "type": "string",
                        "description": "Version specification (optional)",
                        "default": ""
                    }
                },
                "required": ["package_name", "programming_language"]
            }
        )
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict[str, Any] | None) -> CallToolResult:
    """Handle tool calls."""
    if arguments is None:
        arguments = {}
    
    try:
        if name == "check_arm64_compatibility":
            return await check_arm64_compatibility(arguments)
        elif name == "check_single_package":
            return await check_single_package(arguments)
        else:
            raise ValueError(f"Unknown tool: {name}")
    
    except Exception as e:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: {str(e)}")],
            isError=True
        )

async def check_arm64_compatibility(arguments: dict[str, Any]) -> CallToolResult:
    """Check ARM64 compatibility for dependencies in a project file."""
    file_content = arguments.get("file_content", "")
    file_type = arguments.get("file_type", "auto")
    filename = arguments.get("filename", "dependencies")
    
    if not file_content.strip():
        return CallToolResult(
            content=[TextContent(type="text", text="Error: file_content cannot be empty")],
            isError=True
        )
    
    # Auto-detect file type if needed
    if file_type == "auto":
        file_type = _detect_file_type_from_content(file_content, filename)
    
    # Route to language-specific handlers
    if file_type == "python":
        return await _check_python_compatibility(file_content, filename)
    elif file_type == "nodejs":
        return await _check_nodejs_compatibility(file_content, filename)
    elif file_type == "java":
        return await _check_java_compatibility(file_content, filename)
    elif file_type == "dotnet":
        return await _check_dotnet_compatibility(file_content, filename)
    elif file_type == "golang":
        return await _check_golang_compatibility(file_content, filename)
    else:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: Unsupported file type: {file_type}")],
            isError=True
        )

async def check_single_package(arguments: dict[str, Any]) -> CallToolResult:
    """Check ARM64 compatibility for a single package."""
    package_name = arguments.get("package_name", "")
    programming_language = arguments.get("programming_language", "")
    current_version = arguments.get("version_spec", "")
    
    if not package_name:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: package_name is required")],
            isError=True
        )
    
    if not programming_language:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: programming_language is required")],
            isError=True
        )
    
    # Get appropriate checker
    app = GDCApplication()
    checker = app.checkers.get(programming_language)
    if not checker:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: Unsupported programming language: {programming_language}")],
            isError=True
        )
    
    # Check single package
    result = checker.check_package_compatibility(package_name, current_version)
    
    response_text = f"""# {package_name} ({programming_language})

**Version:** {current_version or 'latest'} → {result.latest_version}
**Status:** {result.status}"""
    
    if result.remarks:
        response_text += f"\n**Remarks:** {result.remarks}"
    
    return CallToolResult(
        content=[TextContent(type="text", text=response_text)]
    )


def _detect_file_type_from_content(file_content: str, filename: str) -> str:
    """Detect file type from content and filename."""
    filename_lower = filename.lower()
    content_stripped = file_content.strip()
    
    # Check filename patterns first
    if filename_lower.endswith('requirements.txt') or filename_lower.endswith('requirements-dev.txt'):
        return "python"
    elif filename_lower.endswith('package.json'):
        return "nodejs"
    elif filename_lower.endswith(('pom.xml', 'build.gradle', 'build.gradle.kts')):
        return "java"
    elif filename_lower.endswith(('.csproj', '.fsproj', '.vbproj')):
        return "dotnet"
    elif filename_lower.endswith('go.mod'):
        return "golang"
    
    # Check content patterns
    if content_stripped.startswith('{') and content_stripped.endswith('}'):
        try:
            json_data = json.loads(file_content)
            if 'dependencies' in json_data or 'devDependencies' in json_data:
                return "nodejs"
        except json.JSONDecodeError:
            pass
    
    if content_stripped.startswith('<?xml') or '<project' in content_stripped:
        if 'maven' in content_stripped.lower() or 'pom' in filename_lower:
            return "java"
        elif any(tag in content_stripped for tag in ['<Project', '<PropertyGroup', '<PackageReference']):
            return "dotnet"
    
    if content_stripped.startswith('module ') and 'go ' in content_stripped:
        return "golang"
    
    if 'apply plugin:' in content_stripped or 'dependencies {' in content_stripped:
        return "java"
    
    # Default to python for plain text files
    return "python"

async def _check_python_compatibility(file_content: str, filename: str) -> CallToolResult:
    """Check ARM64 compatibility for Python requirements files."""
    # Validate Python requirements format
    lines = file_content.strip().split('\n')
    valid_lines = []
    
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        # Basic validation for Python package format
        if not any(c in line for c in ['==', '>=', '<=', '>', '<', '~=']) and '==' not in line:
            # Simple package name without version
            if line.replace('-', '').replace('_', '').replace('.', '').isalnum():
                valid_lines.append(line)
        else:
            valid_lines.append(line)
    
    if not valid_lines:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: No valid Python packages found in requirements file")],
            isError=True
        )
    
    return await _process_with_checker(file_content, "python", filename)

async def _check_nodejs_compatibility(file_content: str, filename: str) -> CallToolResult:
    """Check ARM64 compatibility for Node.js package.json files."""
    # Handle escaped JSON strings (common in API calls)
    processed_content = file_content
    content_stripped = file_content.strip()
    
    if content_stripped.startswith('{') and content_stripped.endswith('}'):
        try:
            # Try to parse as-is first
            json.loads(file_content)
        except json.JSONDecodeError:
            try:
                # If that fails, try to decode escaped JSON
                processed_content = file_content.encode().decode('unicode_escape')
                json.loads(processed_content)
                file_content = processed_content
            except (json.JSONDecodeError, UnicodeDecodeError):
                return CallToolResult(
                    content=[TextContent(type="text", text="Error: Invalid JSON format in package.json file")],
                    isError=True
                )
    
    # Validate JSON structure for Node.js
    try:
        json_data = json.loads(file_content)
        if not isinstance(json_data, dict):
            return CallToolResult(
                content=[TextContent(type="text", text="Error: package.json must be a JSON object")],
                isError=True
            )
        
        # Check for dependencies
        has_deps = any(key in json_data for key in ['dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'])
        if not has_deps:
            return CallToolResult(
                content=[TextContent(type="text", text="Error: No dependencies found in package.json")],
                isError=True
            )
            
    except json.JSONDecodeError as e:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: Invalid JSON in package.json: {str(e)}")],
            isError=True
        )
    
    return await _process_with_checker(file_content, "nodejs", filename)

async def _check_java_compatibility(file_content: str, filename: str) -> CallToolResult:
    """Check ARM64 compatibility for Java build files (pom.xml, build.gradle)."""
    content_stripped = file_content.strip()
    filename_lower = filename.lower()
    
    if filename_lower.endswith('pom.xml') or 'pom.xml' in filename_lower:
        # Validate Maven POM structure
        if not content_stripped.startswith('<?xml') and '<project' not in content_stripped:
            return CallToolResult(
                content=[TextContent(type="text", text="Error: Invalid Maven POM XML format")],
                isError=True
            )
        
        if '<dependencies>' not in content_stripped and '<dependency>' not in content_stripped:
            return CallToolResult(
                content=[TextContent(type="text", text="Error: No dependencies found in Maven POM")],
                isError=True
            )
    
    elif filename_lower.endswith(('.gradle', '.gradle.kts')):
        # Validate Gradle build file
        if 'dependencies {' not in content_stripped and 'implementation ' not in content_stripped:
            return CallToolResult(
                content=[TextContent(type="text", text="Error: No dependencies found in Gradle build file")],
                isError=True
            )
    
    else:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: Unsupported Java build file format")],
            isError=True
        )
    
    return await _process_with_checker(file_content, "java", filename)

def _preprocess_xml_content(content: str) -> str:
    """Preprocess XML content to handle common encoding and formatting issues."""
    # Remove BOM if present
    if content.startswith('\ufeff'):
        content = content[1:]
    
    # Remove null bytes that can cause parsing issues
    content = content.replace('\x00', '')
    
    # Normalize line endings
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    
    return content.strip()

async def _check_dotnet_compatibility(file_content: str, filename: str) -> CallToolResult:
    """Check ARM64 compatibility for .NET project files."""
    
    # Preprocess content to handle encoding and formatting issues
    try:
        processed_content = _preprocess_xml_content(file_content)
    except Exception as e:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: Failed to preprocess .NET project file: {str(e)}")],
            isError=True
        )
    
    # Validate .NET project file structure
    if not any(tag in processed_content for tag in ['<Project', '<PropertyGroup']):
        return CallToolResult(
            content=[TextContent(type="text", text="Error: Invalid .NET project file format. File should contain <Project> or <PropertyGroup> elements.")],
            isError=True
        )
    
    # Validate XML structure using secure XML parser with improved error handling
    try:
        # Use defusedxml for secure XML parsing to prevent XXE attacks
        try:
            from defusedxml import ElementTree as ET
        except ImportError:
            return CallToolResult(
                content=[TextContent(type="text", text="Error: defusedxml is required for secure XML parsing. Please install it with: pip install defusedxml")],
                isError=True
            )
        
        # Try parsing with better error messages
        try:
            ET.fromstring(processed_content)
        except ET.ParseError as parse_error:
            # Provide more helpful error message
            error_msg = str(parse_error).lower()
            if "not well-formed" in error_msg:
                return CallToolResult(
                    content=[TextContent(type="text", text="Error: .NET project file contains malformed XML. Please check for unclosed tags, missing quotes around attributes, or invalid characters.")],
                    isError=True
                )
            elif "invalid token" in error_msg:
                return CallToolResult(
                    content=[TextContent(type="text", text="Error: .NET project file contains invalid characters or encoding issues. Please ensure the file is saved in UTF-8 or UTF-16 encoding.")],
                    isError=True
                )
            elif "no element found" in error_msg:
                return CallToolResult(
                    content=[TextContent(type="text", text="Error: .NET project file appears to be empty or contains no valid XML elements.")],
                    isError=True
                )
            else:
                return CallToolResult(
                    content=[TextContent(type="text", text=f"Error: Invalid XML in .NET project file: {str(parse_error)}")],
                    isError=True
                )
                
    except Exception as e:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: Failed to validate .NET project file: {str(e)}")],
            isError=True
        )
    
    # Check for package references
    if '<PackageReference' not in processed_content and '<ProjectReference' not in processed_content:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: No package references found in .NET project file")],
            isError=True
        )
    
    # Use processed content for the checker
    return await _process_with_checker(processed_content, "dotnet", filename)

async def _check_golang_compatibility(file_content: str, filename: str) -> CallToolResult:
    """Check ARM64 compatibility for Go module files."""
    content_stripped = file_content.strip()
    
    # Validate Go module file structure
    if not content_stripped.startswith('module '):
        return CallToolResult(
            content=[TextContent(type="text", text="Error: Invalid go.mod file format - must start with 'module'")],
            isError=True
        )
    
    # Check for Go version declaration
    if 'go ' not in content_stripped:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: No Go version specified in go.mod file")],
            isError=True
        )
    
    # Check for dependencies (require block or require statements)
    if 'require' not in content_stripped:
        return CallToolResult(
            content=[TextContent(type="text", text="Error: No dependencies found in go.mod file")],
            isError=True
        )
    
    return await _process_with_checker(file_content, "golang", filename)

async def _process_with_checker(file_content: str, file_type: str, filename: str) -> CallToolResult:
    """Process file content with the appropriate checker."""
    # Create a temporary file with the content
    with tempfile.NamedTemporaryFile(mode='w', suffix=_get_file_suffix(filename, file_type), delete=False) as temp_file:
        temp_file.write(file_content)
        temp_file.flush()  # Ensure content is written to disk
        temp_file_path = temp_file.name
    
    try:
        # Create GDC application and process the file
        app = GDCApplication()
        
        # Get appropriate checker
        checker = app.checkers.get(file_type)
        if not checker:
            return CallToolResult(
                content=[TextContent(type="text", text=f"Error: Unsupported file type: {file_type}")],
                isError=True
            )
        
        # Process dependencies
        results = checker.process_dependencies(temp_file_path)
        
        # Format results
        summary = _format_results_summary(results)
        detailed_results = _format_detailed_results(results)
        
        response_text = f"""# ARM64 Compatibility Analysis ({file_type})

{summary}

{detailed_results}"""
        
        return CallToolResult(
            content=[TextContent(type="text", text=response_text)]
        )
    
    finally:
        # Clean up temporary file
        try:
            os.unlink(temp_file_path)
        except:
            pass

def _get_file_suffix(filename: str, file_type: str) -> str:
    """Get appropriate file suffix based on filename and type."""
    if filename.endswith(('.txt', '.json', '.xml', '.gradle', '.csproj', '.fsproj', '.vbproj', '.mod', '.sum')):
        return Path(filename).suffix
    
    suffix_map = {
        'python': '.txt',
        'nodejs': '.json',
        'java': '.xml',
        'dotnet': '.csproj',
        'golang': '.mod'
    }
    
    return suffix_map.get(file_type, '.txt')

def _format_results_summary(results) -> str:
    """Format concise results summary to minimize token usage."""
    if not results:
        return "No packages found."
    
    total = len(results)
    by_type = {}
    by_status = {}
    
    for result in results:
        pkg_type = result.programming_language
        by_type[pkg_type] = by_type.get(pkg_type, 0) + 1
        
        # Categorize status
        if result.status.startswith('Compatible') and 'Incompatible' not in result.status:
            category = 'Compatible'
        elif 'Manual Verification Required' in result.status:
            category = 'Manual Verification'
        elif 'Incompatible' in result.status:
            category = 'Incompatible'
        else:
            category = 'Errors/Unknown'
        
        by_status[category] = by_status.get(category, 0) + 1
    
    summary = f"**Total:** {total} packages\n\n"
    
    if by_type:
        summary += "**Languages:** "
        type_parts = [f"{pkg_type.title()} ({count})" for pkg_type, count in by_type.items()]
        summary += ", ".join(type_parts) + "\n\n"
    
    if by_status:
        summary += "**Status:** "
        status_parts = [f"{status} ({count})" for status, count in by_status.items()]
        summary += ", ".join(status_parts)
    
    return summary

def _format_detailed_results(results) -> str:
    """Format detailed results grouped by programming language to reduce token usage."""
    if not results:
        return "No results to display."
    
    # Group results by programming language
    grouped_results = {}
    for result in results:
        lang = result.programming_language
        if lang not in grouped_results:
            grouped_results[lang] = []
        grouped_results[lang].append(result)
    
    detailed = ""
    
    # Format each language group
    for lang, lang_results in grouped_results.items():
        detailed += f"## {lang.title()} Packages\n\n"
        
        for result in lang_results:
            detailed += f"**{result.name}**\n"
            detailed += f"- Current Version: {result.current_version or 'latest'}\n"
            detailed += f"- Latest Version: {result.latest_version}\n"
            detailed += f"- Status: {result.status}\n"
            if result.remarks:
                detailed += f"- Remarks: {result.remarks}\n"
            detailed += "\n"
        
        detailed += "\n"
    
    return detailed

async def async_main():
    """Async main entry point for the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="gdc-mcp-server",
                server_version="1.0.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={}
                )
            )
        )

def main():
    """Synchronous entry point for the MCP server (used by setuptools)."""
    asyncio.run(async_main())

if __name__ == "__main__":
    main()