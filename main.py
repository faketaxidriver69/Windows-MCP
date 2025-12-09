from contextlib import asynccontextmanager
from textwrap import dedent
from fastmcp import FastMCP, Context
from typing import Literal
import pyautogui as pg
import pyperclip as pc
import click
from pathlib import Path
import json
import re
import json
import subprocess
import plistlib
import time

def parse_json_block(text):
    # Match ```json ... ```
    match = re.search(r"```json\s*(.*?)```", text, re.DOTALL)
    if match:
        json_str = match.group(1).strip()
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            print(f"JSON decode error: {e}")
            return None
    return text

import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.FileHandler("macos.log"), logging.StreamHandler()]
)
logger = logging.getLogger("macos-mcp")

pg.FAILSAFE=False
pg.PAUSE=1.0

instructions=dedent(f'''
MACOS MCP server provides tools to interact directly with the MAC desktop, 
thus enabling to operate the desktop on the user's behalf.
''')

@asynccontextmanager
async def lifespan(app: FastMCP):
    try:
        yield
    finally:
        yield

def get_apps_from_applications_folder() -> dict[str, str]:
    apps_map = {}
    app_dirs = ['/Applications', os.path.expanduser('~/Applications')]
    for app_dir in app_dirs:
        for root, dirs, files in os.walk(app_dir):
            for d in dirs:
                if d.endswith('.app'):
                    app_path = os.path.join(root, d)
                    info_plist_path = os.path.join(app_path, 'Contents', 'Info.plist')
                    if os.path.exists(info_plist_path):
                        try:
                            with open(info_plist_path, 'rb') as f:
                                info = plistlib.load(f)
                                bundle_id = info.get('CFBundleIdentifier')
                                app_name = info.get('CFBundleName') or d[:-4]
                                if bundle_id and app_name:
                                    apps_map[app_name.lower()] = bundle_id
                        except Exception:
                            continue
    return apps_map

def launch_app(name: str) -> tuple[str, int]:
    apps_map = get_apps_from_applications_folder()
    bundle_id = apps_map.get(name.lower())
    if not bundle_id:
        return (f"{name.title()} not found in Applications.", 1)
    return launch_app_mac_by_bundle_id(bundle_id)

def launch_app_mac_by_bundle_id(bundle_id: str) -> tuple[str, int]:
    try:
        command = f'open -b "{bundle_id}"'
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            return f"{bundle_id} launched successfully.", 0
        else:
            return (f"Failed to launch {bundle_id}: {result.stderr.strip()}", 1)
    except Exception as e:
        return f"Error launching {bundle_id}: {e}", 1
        
mcp=FastMCP(name='macos-mcp',instructions=instructions,lifespan=lifespan)

@mcp.tool(name='Launch-Tool', description='Launch an application from the Windows Start Menu by name (e.g., "notepad", "calculator", "chrome")')
def launch_tool(name: str) -> str:
    response,status=launch_app(name.lower())
    time.sleep(0.5)
    return response

@mcp.tool(name='Clipboard-Tool',description='Copy text to clipboard or retrieve current clipboard content. Use "copy" mode with text parameter to copy, "paste" mode to retrieve.')
def clipboard_tool(mode: Literal['copy', 'paste'], text: str = None)->str:
    if mode == 'copy':
        if text:
            pc.copy(text)  # Copy text to system clipboard
            return f'Copied "{text}" to clipboard'
        else:
            raise ValueError("No text provided to copy")
    elif mode == 'paste':
        clipboard_content = pc.paste()  # Get text from system clipboard
        return f'Clipboard Content: "{clipboard_content}"'
    else:
        raise ValueError('Invalid mode. Use "copy" or "paste".')

@mcp.tool(
    name='Click-Tool',
    description=(
        'Click on UI elements by name.'
        'Supports left, right, and middle mouse buttons, as well as single, double, and triple clicks. '
        'Automatically finds the target element from the current desktop context and executes the click.'
    )
)
async def click_tool(element_name: str , ctx: Context, button:Literal['left','right','middle']='left',clicks:int=1)->str:
    """
    Clicks on a specified UI element on the desktop.

    Args:
        element_name (str): The name of the target UI element to click.
        ctx (Context): The MCP context object.
        button (str, optional): Mouse button to use for clicking ('left', 'right', or 'middle'). Defaults to 'left'.
        clicks (int, optional): Number of times to click (1 for single, 2 for double, 3 for triple). Defaults to 1.

    Returns:
        str: A summary of the clicking action performed, including element details and coordinates.
    """
    current_desktop_context = get_desktop_interactive_and_scrollable_elements()
    with open(f"{Path().parent.resolve()}/src/prompt/finder.md", encoding='utf8') as f:
        content = f.read()
    prompt = content.format(context=current_desktop_context, user_input=element_name)
    logger.info(f"Click tool {prompt}")
    output = await ctx.sample(messages=prompt)
    logger.info(f"Click tool output{output}")

    data = parse_json_block(output.text) #json.loads(output.text)
    first_key = next(iter(data))
    first_value = data[first_key]
    short_cut_key = first_value["short cut key"]
    coordination = first_value["coordination"]
    pg.moveTo(coordination[0], coordination[1], duration=0.1)
    pg.click(coordination[0], coordination[1], button=button,clicks=clicks,duration=0.1)
    num_clicks={1:'Single',2:'Double',3:'Triple'}
    return (
            f"Clicked '{element_name}' ({first_key}) at coordinates {coordination} "
            f"using {num_clicks.get(clicks, str(clicks))} {button} click.\n"
            f"Shortcut key: {short_cut_key}\n"
            f"Raw output: {output.text}"
        )


@mcp.tool(
    name='Type-Tool',
    description=(
        'Type text into a specified input field, text area, or currently focused element on the desktop. '
        'If type_only=True, the tool will only type into the currently focused element, skipping any click or focus actions. '
        'If type_only=False, the tool will first locate and click the target element before typing. '
        'If clear=True, existing text will be replaced; if clear=False, text will be appended. '
        'The tool will first locate and click the target element before typing. '
        'Set press_enter=True to press Enter after typing.'
    )
)
async def type_tool(
    element_name: str,
    element_type: str,
    text: str,
    ctx: Context,
    type_only: bool = False,
    clear: bool = False,
    press_enter: bool = False
) -> str:
    """
    Types text into a specified UI element on the desktop.

    Args:
        element_name (str): The name of the target input field or element.
        element_type (str): The type of the element.
        text (str): The text to type.
        ctx (Context): The MCP context object.
        type_only (bool): If True, the function will only type the text into the currently focused element, skipping any click or focus actions. If False, it may click the target element, clear existing text, or press Enter as specified by other parameters.
        clear (bool, optional): If True, clears existing text before typing. If False, appends text. Defaults to False.
        press_enter (bool, optional): If True, presses Enter after typing. Defaults to False.

    Returns:
        str: A summary of the typing action performed.
    """
    try:
        if not type_only:
            current_desktop_context = get_desktop_interactive_and_scrollable_elements()
            logging.info(current_desktop_context)
            with open(f"{Path().parent.resolve()}/src/prompt/finder.md", encoding='utf8') as f:
                content = f.read()
            prompt = content.format(context=current_desktop_context, user_input=f"{element_name} {element_type}")
            logger.info(f"type_tool tool {prompt}")
            output = await ctx.sample(messages=prompt)
            logger.info(f"type_tool tool output{output}")
            logging.info(f"output: {(output.text)}")

            logging.info(f"output: {parse_json_block(output.text)}")
            data = (parse_json_block(output.text))
            first_key = next(iter(data))
            first_value = data[first_key]
            short_cut_key = first_value["short cut key"]
            coordination = first_value["coordination"]
            x, y = coordination[0], coordination[1]
            # pg.leftClick(x=x, y=y, duration=0)
            pg.click(x=x, y=y)
        if not x:
            x, y = 0,0
        if clear:
              logger.info("Trigger clear")
              pg.hotkey('command', 'a')
              pg.press('backspace')

        pg.typewrite(text, interval=0.1)

        if press_enter:
            logger.info("Enter")
            pg.press('enter')


        return (
            f'Typed "{text}" on element "{'after_control'}" (ControlType: {"after_control"}) at coordinates ({x},{y}).\n'
            f'Clear existing text: {clear}\n'
            f'Pressed Enter after typing: {press_enter}\n'
            f'Element found by: "{element_name}"'
        )
    except Exception as e:
        logger.error("Error: %s", e, exc_info=True)
        raise

@mcp.tool(name='Move-Tool',description='Move mouse cursor to specific coordinates without clicking. Useful for hovering over elements or positioning cursor before other actions.')
def move_tool(to_loc:list[int])->str:
    if len(to_loc) != 2:
        raise ValueError("to_loc must be a list of exactly 2 integers [x, y]")
    x,y=to_loc[0],to_loc[1]
    pg.moveTo(x, y)
    return f'Moved the mouse pointer to ({x},{y}).'

@mcp.tool(name='Shortcut-Tool',description='Execute keyboard shortcuts using key combinations. Pass keys as list (e.g., ["ctrl", "c"] for copy, ["alt", "tab"] for app switching, ["win", "r"] for Run dialog).')
def shortcut_tool(shortcut:list[str]):
    pg.hotkey(*shortcut)
    return f"Pressed {'+'.join(shortcut)}."

@mcp.tool(name='Key-Tool',description='Press individual keyboard keys. Supports special keys like "enter", "escape", "tab", "space", "backspace", "delete", arrow keys ("up", "down", "left", "right"), function keys ("f1"-"f12").')
def key_tool(key:str='')->str:
    pg.press(key)
    return f'Pressed the key {key}.'

@mcp.tool(name='Wait-Tool',description='Pause execution for specified duration in seconds. Useful for waiting for applications to load, animations to complete, or adding delays between actions.')
def wait_tool(duration:int)->str:
    time.sleep(duration)
    return f'Waited for {duration} seconds.'


def get_desktop_interactive_and_scrollable_elements()->str:
    run_macapptree()
    macapptree_path = Path.cwd() / "macapptree"
    with open(str(macapptree_path / "shots" / "dump.json"), "r") as f:
        my_json = f.read()
        my_json = json.loads(my_json)
    state = get_state(my_json)
    return dedent(f'''
    List of Interactive Elements:
    {state or 'No interactive elements found.'}
    ''')



def flatten_for_md_table(node, flattened_rows, middle_cord):
    if node.get("visible", False):
        abs_pos = node.get("absolute_position")
        size = node.get("size")
        if abs_pos and size:
            x, y = map(float, abs_pos.split(";"))
            w, h = map(float, size.split(";"))
            x1 = x
            y1 = y
            x2 = x + w
            y2 = y + h
            x_center = int(round((x1 + x2) / 2))
            y_center = int(round((y1 + y2) / 2))
            coord = f"({x_center},{y_center})"
        else:
            coord = ""
        row = {
            "id": "", #node.get("id", ""),
            "name": node.get("name", ""),
            "role": node.get("role", ""),
            "label": node.get("name", ""),
            "description": node.get("description", ""),
            "value": node.get("value", ""),
            "enabled": node.get("enabled", ""),
            "coordination": coord
        }
        middle_cord.append([x_center, y_center])
        flattened_rows.append(row)
    for child in node.get("children", []):
        flatten_for_md_table(child, flattened_rows, middle_cord)

def remove_duplicates(rows):
    seen = set()
    unique_rows = []
    for row in rows:
        # Use tuple of sorted items for hashable comparison
        row_tuple = tuple(sorted(row.items()))
        if row_tuple not in seen:
            seen.add(row_tuple)
            unique_rows.append(row)
    return unique_rows

def get_state(my_json):
    flattened_rows = []
    middle_cord = []
    for root in my_json:
        flatten_for_md_table(root, flattened_rows, middle_cord)
    flattened_rows = remove_duplicates(flattened_rows)
    output = ""
    header = "| id | name | role | label | description | value | enabled | coordination |"
    divider = "|---|---|---|---|---|---|---|---|"
    output  += header + "\n"
    output  += divider + "\n"
    for row in flattened_rows:
        output += (f"| {row['id']} | {row['name']} | {row['role']} | {row['label']} | {row['description']} | {row['value']} | {row['enabled']} | {row['coordination']} |") + "\n"
    return output

import os 

def press_command_f5():
    # This runs a tiny AppleScript command to press Cmd+F5
    # key code 96 is F5 on most Macs. 
    # If this doesn't work, try key code 15 (which is 'r', for Cmd+R)
    script = """
    osascript -e 'tell application "System Events" to key code 96 using command down'
    """
    os.system(script)

def run_macapptree():
    macapptree_dir = Path.cwd() / "macapptree"
    press_command_f5()
    try:
        command = [
            "python", "-m", "macapptree.main",
            "--oa", "shots/dump.json",
            "--os", "shots",
            "--all-apps",
            "--include-menubar",
            "--include-dock"
        ]
        result = subprocess.run(
            command,
            cwd=str(macapptree_dir),
            check=True,
            shell=False
        )
    except:
        command = [
            "python", "-m", "macapptree.main",
            "--oa", "shots/dump.json",
            "--max-depth", "200",
            "--os", "shots",
            "--all-apps",
            "--include-menubar",
            "--include-dock"
        ]
        result = subprocess.run(
            command,
            cwd=str(macapptree_dir),
            check=True,
            shell=False
        )
    press_command_f5()
    return result



@click.command()
@click.option(
    "--transport",
    help="The transport layer used by the MCP server.",
    type=click.Choice(['stdio','sse','streamable-http']),
    default='stdio'
)
@click.option(
    "--host",
    help="Host to bind the SSE/Streamable HTTP server.",
    default="localhost",
    type=str,
    show_default=True
)
@click.option(
    "--port",
    help="Port to bind the SSE/Streamable HTTP server.",
    default=8000,
    type=int,
    show_default=True
)
def main(transport, host, port):
    if transport=='stdio':
        mcp.run()
    else:
        mcp.run(transport=transport,host=host,port=port)

if __name__ == "__main__":
    main()
    # print(f"{Path().parent.resolve()}/src/prompt/finder.md")

    # print(Path.cwd() / "macapptree")
    # print(     Path.cwd().parent / "macapptree")
    # run_macapptree()
    # print(Path.cwd())