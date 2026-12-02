import subprocess
from google import genai
from google.genai import types
from dotenv import load_dotenv
import os
from pathlib import Path
load_dotenv()

GEMINI_MODEL=os.getenv("GEMINI_MODEL")
GEMINI_API_KEY=os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("API KEY for model not set")

if not GEMINI_MODEL:
    raise ValueError("Model is not set")

GEMINI_TOOLS=[
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="view",
                description="View the contents of a file or list the entries of a directory.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to the file or directory."},
                    },
                    "required": ["path"],
                },
            ),
            types.FunctionDeclaration(
                name="create",
                description="Create or overwrite a file with the given text.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to the file to create."},
                        "file_text": {"type": "string", "description": "Full text content to write to the file."},
                    },
                    "required": ["path", "file_text"],
                },
            ),
            types.FunctionDeclaration(
                name="str_replace",
                description="Replace the first occurrence of old_str with new_str in a file.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to the file to modify."},
                        "old_str": {"type": "string", "description": "Exact string to replace."},
                        "new_str": {"type": "string", "description": "Replacement string."},
                    },
                    "required": ["path", "old_str", "new_str"],
                },
            ),
            types.FunctionDeclaration(
                name="bash",
                description="Execute a shell command.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "The shell command to execute."},
                    },
                    "required": ["command"],
                },
            ),
            types.FunctionDeclaration(
                name="web_search",
                description="Search the web for up-to-date information.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query."},
                    },
                    "required": ["query"],
                },
            ),
        ]
    )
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


if __name__ == "__main__":
    prompt_content = Path("prompt.md").read_text()
    system_prompt = prompt_content[prompt_content.find("<role>") + 6 : prompt_content.find("</role>")].strip()
    instructions_content = prompt_content[prompt_content.find("<thinking_process>") :].strip()

    client = genai.Client(api_key=GEMINI_API_KEY)

    while True:
        user_input = input("User: ")

        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(text=instructions_content),
                    types.Part.from_text(text=user_input),
                ],
            )
        ]

        while True:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=4096,
                    temperature=0.2,
                    tools=GEMINI_TOOLS,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )

            candidate = response.candidates[0] if response.candidates else None
            parts = candidate.content.parts if candidate and candidate.content and candidate.content.parts else []

            tool_calls = []
            for part in parts:
                if part.text and not part.thought:
                    print(part.text)
                if part.function_call:
                    tool_calls.append(part.function_call)

            if tool_calls:
                contents.append(candidate.content)
                tool_results = []
                print(f"Executing {len(tool_calls)} tool(s) ....")
                for fc in tool_calls:
                    toolname = fc.name
                    tool_input = dict(fc.args or {})
                    print(f"Executing tool: {toolname}")

                    if toolname == "web_search":
                        query = tool_input.get("query", "")
                        print(f"Searched for: {query}")
                        try:
                            search_resp = client.models.generate_content(
                                model=GEMINI_MODEL,
                                contents=query,
                                config=types.GenerateContentConfig(
                                    tools=[types.Tool(google_search=types.GoogleSearch())]
                                ),
                            )
                            result = {"content": search_resp.text or "", "isError": False}
                        except Exception as e:
                            result = {"content": f"Error executing web_search: {e}", "isError": True}
                    else:
                        result = execute_tool(toolname, tool_input)

                    print(result["content"])
                    tool_results.append(
                        types.Part.from_function_response(
                            name=toolname,
                            response=(
                                {"error": result["content"]}
                                if result["isError"]
                                else {"result": result["content"]}
                            ),
                        )
                    )

                contents.append(types.Content(role="user", parts=tool_results))
                continue
            else:
                break