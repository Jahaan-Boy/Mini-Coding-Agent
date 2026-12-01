import subprocess
import anthropic
from dotenv import load_dotenv
import os
from pathlib import Path
load_dotenv()

ANTHROPIC_MODEL="claude-sonnet-4-0"
ANTHROPIC_API_KEY=os.getenv("ANTHROPIC_API_KEY")

if not ANTHROPIC_API_KEY:
    raise ValueError("API KEY for model no set")

if not ANTHROPIC_MODEL:
    raise ValueError("Model is not set")

ANTHROPIC_TOOLS=[
    {"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"},
    {"type": "web_search_20250305", "name": "web_search", "max_uses": 5},
    {"type": "bash_20250124", "name": "bash"},
]

def execute_tool(toolname: str, tool_input: dict) -> dict:
    try:
        if toolname=="view":
            path=Path(str(tool_input.get("path")))
            if path.is_file():
                content=path.read_text()
                return {"content": content, "isError": False}
            elif path.is_dir():
                content="\n".join(sorted([f.name for f in path.iterdir()]))
                return {"content": content, "isError": False}
            else:
                return {"content":f"Error: {path} does not exist", "isError": True}

        elif toolname=="create":
            path=Path(str(tool_input.get("path")))
            content=str(tool_input.get("file_text"))
            if not content:
                return { "content": "Error: No content provided in file_text", "isError": True}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            return {"content": f"File {path} written successfully", "isError": False}

        elif toolname=="str_replace":
            path=Path(str(tool_input.get("path")))
            old_str=str(tool_input.get("old_str"))
            new_str=str(tool_input.get("new_str"))

            if not path.exists():
                return { "content": f"Error: File {path} does not exist", "isError": True }

            content=path.read_text()
            if old_str not in content:
                return { "content": f"Error: String '{old_str}' not found in {path}", "isError": True }

            new_content=content.replace(old_str, new_str, 1)
            path.write_text(new_content)
            return { "content": f"Replaced '{old_str}' with '{new_str}' in {path}", "isError": False }

        elif toolname=="bash":
            command= tool_input.get("command")
            print(command)
            if not command:
                return { "content": "Error: No input in command", "isError": True }

            result=subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )
            output = f"stdout: {result.stdout}\nstderr: {result.stderr}"
            return {"content": output, "isError": result.returncode!=0}

        else:
            return { "content": f"Error: Unknown tool '{toolname}'", "isError": True }

    except Exception as e:
        return { "content": f"Error executing {toolname}: {str(e)}", "isError": True }

    