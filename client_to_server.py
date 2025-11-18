from live_inspect.watch_cursor import WatchCursor
from contextlib import asynccontextmanager
from fastmcp.utilities.types import Image
from src.desktop.service import Desktop
from humancursor import SystemCursor
from markdownify import markdownify
from textwrap import dedent
from fastmcp import FastMCP, Context
from typing import Literal
import uiautomation as ua
import pyautogui as pg
import pyperclip as pc
import requests
import asyncio
import click
from pathlib import Path
import json




# pg.FAILSAFE=False
# pg.PAUSE=1.0

# desktop=Desktop()
# cursor=SystemCursor()
# watch_cursor=WatchCursor()
SERVER_URL = "http://10.68.208.34:8000"
windows_version= requests.get(f"{SERVER_URL}/get-windows-version/").text
default_language= requests.get(f"{SERVER_URL}/get-default-language/").text


instructions=dedent(f'''
Windows MCP server provides tools to interact directly with the {windows_version} desktop, 
thus enabling to operate the desktop on the user's behalf.
''')

# @asynccontextmanager
# async def lifespan(app: FastMCP):
#     """Runs initialization code before the server starts and cleanup code after it shuts down."""
#     try:
#         watch_cursor.start()
#         await asyncio.sleep(1) # Simulate startup latency
#         yield
#     finally:
#         watch_cursor.stop()

mcp=FastMCP(name='windows-mcp',instructions=instructions)

@mcp.tool(name='Launch-Tool', description='Launch an application from the Windows Start Menu by name (e.g., "notepad", "calculator", "chrome")')
def launch_tool(name: str) -> str:
    data = {"name": name}
    return requests.post(f"{SERVER_URL}/launch-tool/", params=data).text
    
@mcp.tool(name='Powershell-Tool', description='Execute PowerShell commands and return the output with status code')
def powershell_tool(command: str) -> str:
    return requests.post(f"{SERVER_URL}/powershell-tool/", params={"command" : command}).text


    
@mcp.tool(name='Clipboard-Tool',description='Copy text to clipboard or retrieve current clipboard content. Use "copy" mode with text parameter to copy, "paste" mode to retrieve.')
def clipboard_tool(mode: Literal['copy', 'paste'], text: str = None)->str:
    payload = {"mode": mode}
    if text is not None:
        payload["text"] = text 
    response = requests.post(f"{SERVER_URL}/clipboard-tool/", params=payload)
    return response.text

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
    current_desktop_context = requests.get(f"{SERVER_URL}/get-current-desktop-context/").text
    with open(f"{Path().parent.resolve()}\\src\\prompt\\finder.md", encoding='utf8') as f:
        content = f.read()
    prompt = content.format(context=current_desktop_context, user_input=element_name)
    output = await ctx.sample(messages=prompt)
    data = json.loads(output.text)
    first_key = next(iter(data))
    first_value = data[first_key]
    short_cut_key = first_value["short cut key"]
    coordination = first_value["coordination"]

    response = requests.post(f"{SERVER_URL}/clipboard-tool/", 
                             params={
                                 "coordination_x": coordination[0]
                                 ,"coordination_y": coordination[1] ,
                                 "button": button ,
                                 "clicks": clicks
                             }).text

    num_clicks={1:'Single',2:'Double',3:'Triple'}
    return (
            f"Clicked '{element_name}' ({first_key}) at coordinates {coordination} "
            f"using {num_clicks.get(clicks, str(clicks))} {button} click.\n"
            f"Shortcut key: {short_cut_key}\n"
            f"{response}\n"
            f"Raw output: {output.text}"
        )

@mcp.tool(
    name='Type-Tool',
    description=(
        'Type text into a specified input field, text area, or currently focused element on the desktop. '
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
        clear (bool, optional): If True, clears existing text before typing. If False, appends text. Defaults to False.
        press_enter (bool, optional): If True, presses Enter after typing. Defaults to False.

    Returns:
        str: A summary of the typing action performed.
    """
    current_desktop_context =requests.get(f"{SERVER_URL}/get-desktop-interactive-and-scrollable-elements/").text
    with open(f"{Path().parent.resolve()}\\src\\prompt\\finder.md", encoding='utf8') as f:
        content = f.read()
    prompt = content.format(context=current_desktop_context, user_input=f"{element_name} {element_type}")
    output = await ctx.sample(messages=prompt)
    data = json.loads(output.text)
    first_key = next(iter(data))
    first_value = data[first_key]
    short_cut_key = first_value["short cut key"]
    coordination = first_value["coordination"]
    x, y = coordination[0], coordination[1]

    payload = {    "coordination_x": x,
    "coordination_y": y,
    "text": text}
    if clear is not None:
        payload["clear"] = clear
    if press_enter is not None:
        payload["press_enter"] = press_enter

    response = requests.post(f"{SERVER_URL}/type-tool/", params=payload).text

    return (
        f'{response}'
        f'Shortcut key: {short_cut_key}\n'
        f'Element found by: "{element_name}"'
    )


@mcp.tool(name='Resize-Tool',description='Resize active application window (e.g., "notepad", "calculator", "chrome", etc.) to specific size (WIDTHxHEIGHT) or move to specific location (X,Y).')
def resize_tool(size:list[int]=None,loc:list[int]=None)->str:
    if size is not None and len(size) != 2:
        raise ValueError("Size must be a list of exactly 2 integers [width, height]")
    if loc is not None and len(loc) != 2:
        raise ValueError("Location must be a list of exactly 2 integers [x, y]")

    payload = {
        "size_x" : size[0],
        "size_y" : size[1],
        "loc_x" : loc[0],
        "loc_y" : loc[1]
    }
    response = requests.post(f"{SERVER_URL}/resize-tool/", params=payload).text
    return response

@mcp.tool(name='Switch-Tool',description='Switch to a specific application window (e.g., "notepad", "calculator", "chrome", etc.) and bring to foreground.')
def switch_tool(name: str) -> str:
    return requests.post(f"{SERVER_URL}/switch-tool/", params={"name": name}).text

@mcp.tool(name='Scroll-Tool',description='Scroll at specific coordinates or current mouse position. Use wheel_times to control scroll amount (1 wheel = ~3-5 lines). Essential for navigating lists, web pages, and long content.')
def scroll_tool(loc:list[int]=None,type:Literal['horizontal','vertical']='vertical',direction:Literal['up','down','left','right']='down',wheel_times:int=1)->str:

    payload = {
        "loc_x": loc[0],
        "loc_y": loc[1],
        "type": type,
        "direction": direction,
        "wheel_times": wheel_times
    }

    return requests.post(f"{SERVER_URL}/scroll-tool/", params=payload).text

@mcp.tool(name='Drag-Tool',description='Drag and drop operation from source coordinates to destination coordinates. Useful for moving files, resizing windows, or drag-and-drop interactions.')
def drag_tool(from_loc:list[int],to_loc:list[int])->str:
    if len(from_loc) != 2:
        raise ValueError("from_loc must be a list of exactly 2 integers [x, y]")
    if len(to_loc) != 2:
        raise ValueError("to_loc must be a list of exactly 2 integers [x, y]")
    x1,y1=from_loc[0],from_loc[1]
    x2,y2=to_loc[0],to_loc[1]
    payload = {
        "from_loc_x": x1,
        "from_loc_y": y1,
        "to_loc_x": x2,
        "to_loc_y": y2
    }
    return requests.post(f"{SERVER_URL}/drag-tool/", params=payload).text

@mcp.tool(name='Move-Tool',description='Move mouse cursor to specific coordinates without clicking. Useful for hovering over elements or positioning cursor before other actions.')
def move_tool(to_loc:list[int])->str:
    if len(to_loc) != 2:
        raise ValueError("to_loc must be a list of exactly 2 integers [x, y]")
    payload = {
        "to_loc_x": to_loc[0],
        "to_loc_y": to_loc[1],

    }
    return requests.post(f"{SERVER_URL}/move-tool/", params=payload).text


@mcp.tool(name='Shortcut-Tool',description='Execute keyboard shortcuts using key combinations. Pass keys as list (e.g., ["ctrl", "c"] for copy, ["alt", "tab"] for app switching, ["win", "r"] for Run dialog).')
def shortcut_tool(shortcut:list[str]):

    return requests.post(f"{SERVER_URL}/shortcut-tool/", json=shortcut).text

@mcp.tool(name='Key-Tool',description='Press individual keyboard keys. Supports special keys like "enter", "escape", "tab", "space", "backspace", "delete", arrow keys ("up", "down", "left", "right"), function keys ("f1"-"f12").')
def key_tool(key:str='')->str:
    payload = {
        "key": key
    }
    return requests.post(f"{SERVER_URL}/key-tool/", params=payload).text

@mcp.tool(name='Wait-Tool',description='Pause execution for specified duration in seconds. Useful for waiting for applications to load, animations to complete, or adding delays between actions.')
def wait_tool(duration:int)->str:
    payload = {
        "duration": duration
    }
    return requests.post(f"{SERVER_URL}/wait-tool/", params=payload).text

@mcp.tool(name='Scrape-Tool',description='Fetch and convert webpage content to markdown format. Provide full URL including protocol (http/https). Returns structured text content suitable for analysis.')
def scrape_tool(url:str)->str:
    payload = {
        "url": url
    }
    return requests.post(f"{SERVER_URL}/scrape-tool/", params=payload).text


# def get_desktop_interactive_and_scrollable_elements()->str:
#     desktop_state=desktop.get_state(use_vision=False)
#     interactive_elements=desktop_state.tree_state.interactive_elements_to_string()
#     scrollable_elements=desktop_state.tree_state.scrollable_elements_to_string()
#     return dedent(f'''
#     List of Interactive Elements:
#     {interactive_elements or 'No interactive elements found.'}

#     List of Scrollable Elements:
#     {scrollable_elements or 'No scrollable elements found.'}
#     ''')

# def get_current_desktop_context()->str:
#     desktop_state=desktop.get_state(use_vision=False)
#     interactive_elements=desktop_state.tree_state.interactive_elements_to_string()
#     informative_elements=desktop_state.tree_state.informative_elements_to_string()
#     scrollable_elements=desktop_state.tree_state.scrollable_elements_to_string()
#     apps=desktop_state.apps_to_string()
#     active_app=desktop_state.active_app_to_string()
#     return dedent(f'''
#     Default Language of User:
#     {default_language} with encoding: {desktop.encoding}
                            
#     Focused App:
#     {active_app}

#     Opened Apps:
#     {apps}

#     List of Interactive Elements:
#     {interactive_elements or 'No interactive elements found.'}

#     List of Informative Elements:
#     {informative_elements or 'No informative elements found.'}

#     List of Scrollable Elements:
#     {scrollable_elements or 'No scrollable elements found.'}
#     ''')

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
    # payload = {
    #     "shortcut": ["ad","asd"]
    # }
    # # print( requests.post(f"{SERVER_URL}/shortcut-tool/", params=payload).text)
    # print(requests.post(f"{SERVER_URL}/shortcut-tool/", json=payload).text)

