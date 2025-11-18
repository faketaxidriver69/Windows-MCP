from typing import Union
from live_inspect.watch_cursor import WatchCursor
from contextlib import asynccontextmanager
from fastmcp.utilities.types import Image
from src.desktop.service import Desktop
from humancursor import SystemCursor
from textwrap import dedent
from typing import Literal, Dict, List
import pyautogui as pg
import uiautomation as auto
import pyperclip as pc
import time
from markdownify import markdownify
import requests
from pydantic import BaseModel

pg.FAILSAFE=False
pg.PAUSE=1.0

desktop=Desktop()
cursor=SystemCursor()
watch_cursor=WatchCursor()
windows_version=desktop.get_windows_version()
default_language=desktop.get_default_language()
from fastapi import FastAPI, Body
import uvicorn

app = FastAPI(title="Windows-use-server")


@app.get("/get-windows-version/")
def get_windows_version():
    return f"{windows_version}"

@app.get("/get-default-language/")
def get_default_language():
    return f"{default_language}"

@app.post("/launch-tool/")
def launch_tool(name: str) -> Dict[str, str]:
    with auto.UIAutomationInitializerInThread():
        response, status = desktop.launch_app(name.lower())
        if status != 0:
            return {"error": str(response)}

        consecutive_waits = 2
        for _ in range(consecutive_waits):
            if not desktop.is_app_running(name):
                pg.sleep(1.0)
        if not desktop.is_app_running(name):
            {"message": f"Unable to load"}

    return {"message": f"Launching {name.title()}, please wait for it to load."}

@app.post("/powershell-tool/")
def powershell_tool(command: str) -> str:
    response,status_code=desktop.execute_command(command)
    return f'Response: {response}\nStatus Code: {status_code}'

@app.post("/clipboard-tool/")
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

@app.post("/click-tool/")
def click_tool(coordination_x: int,coordination_y: int ,button:Literal['left','right','middle']='left',clicks:int=1)->str:
    with auto.UIAutomationInitializerInThread():
        before_control=desktop.get_element_under_cursor()
        pg.moveTo(coordination_x, coordination_y, duration=0.5)
        after_control=desktop.get_element_under_cursor()
        pg.click(coordination_x, coordination_y, button=button,clicks=clicks,duration=0.2)
    return (
            f"Before control: {before_control.Name} ({before_control.ControlTypeName})\n"
            f"After control: {after_control.Name} ({after_control.ControlTypeName})\n"
            )


@app.post("/type-tool/")
def type_tool(
    coordination_x: int,
    coordination_y: int,
    text: str,
    clear: bool = False,
    press_enter: bool = False
) -> str:
    with auto.UIAutomationInitializerInThread():
        before_control = desktop.get_element_under_cursor()
        x, y = coordination_x, coordination_y
        pg.leftClick(x=x, y=y, duration=0.2)
        after_control = desktop.get_element_under_cursor()

        if clear:
            pg.hotkey('ctrl', 'a')
            pg.press('backspace')

        pg.typewrite(text, interval=0.1)
        if press_enter:
            pg.press('enter')
    return (
        f'Typed "{text}" on element "{after_control.Name}" (ControlType: {after_control.ControlTypeName}) at coordinates ({x},{y}).\n'
        f'Clear existing text: {clear}\n'
        f'Pressed Enter after typing: {press_enter}\n'
    )

@app.post("/resize-tool/")
def resize_tool(size_x: int, size_y: int ,loc_x: int, loc_y: int)->str:
    size = [size_x, size_y]
    loc = [loc_x, loc_y]
    size_tuple = tuple(size) if size is not None else None
    loc_tuple = tuple(loc) if loc is not None else None
    with auto.UIAutomationInitializerInThread():
        response,_=desktop.resize_app(size_tuple,loc_tuple)
    return response

@app.post("/switch-tool/")
def switch_tool(name: str) -> str:
    with auto.UIAutomationInitializerInThread():
        response,status=desktop.switch_app(name)
    return response

@app.post("/scroll-tool/")
def scroll_tool(loc_x: int=None, loc_y: int=None, type:Literal['horizontal','vertical']='vertical',direction:Literal['up','down','left','right']='down',wheel_times:int=1)->str:
    loc = [loc_x, loc_y]
    with auto.UIAutomationInitializerInThread():
        if loc:
            if len(loc) != 2:
                return ("Location must be a list of exactly 2 integers [x, y]")
            x,y=loc[0],loc[1]
            pg.moveTo(x, y)
        match type:
            case 'vertical':
                match direction:
                    case 'up':
                        auto.WheelUp(wheel_times)
                    case 'down':
                        auto.WheelDown(wheel_times)
                    case _:
                        return 'Invalid direction. Use "up" or "down".'
            case 'horizontal':
                match direction:
                    case 'left':
                        pg.keyDown('Shift')
                        pg.sleep(0.05)
                        auto.WheelUp(wheel_times)
                        pg.sleep(0.05)
                        pg.keyUp('Shift')
                    case 'right':
                        pg.keyDown('Shift')
                        pg.sleep(0.05)
                        auto.WheelDown(wheel_times)
                        pg.sleep(0.05)
                        pg.keyUp('Shift')
                    case _:
                        return 'Invalid direction. Use "left" or "right".'
            case _:
                return 'Invalid type. Use "horizontal" or "vertical".'
    return f'Scrolled {type} {direction} by {wheel_times} wheel times.'


@app.get("/get-current-desktop-context/")
def get_current_desktop_context()->str:
    with auto.UIAutomationInitializerInThread():
        desktop_state=desktop.get_state(use_vision=False)
    interactive_elements=desktop_state.tree_state.interactive_elements_to_string()
    informative_elements=desktop_state.tree_state.informative_elements_to_string()
    scrollable_elements=desktop_state.tree_state.scrollable_elements_to_string()
    apps=desktop_state.apps_to_string()
    active_app=desktop_state.active_app_to_string()
    return dedent(f'''
    Default Language of User:
    {default_language} with encoding: {desktop.encoding}
                            
    Focused App:
    {active_app}

    Opened Apps:
    {apps}

    List of Interactive Elements:
    {interactive_elements or 'No interactive elements found.'}

    List of Informative Elements:
    {informative_elements or 'No informative elements found.'}

    List of Scrollable Elements:
    {scrollable_elements or 'No scrollable elements found.'}
    ''')


@app.post("/drag-tool/")
def drag_tool(from_loc_x: int,from_loc_y: int, to_loc_x: int,to_loc_y: int)->str:
    x1,y1=from_loc_x,from_loc_y
    x2,y2=to_loc_x,to_loc_y
    with auto.UIAutomationInitializerInThread():
        pg.moveTo(x1, y1)
        pg.dragTo(x2, y2, duration=0.5)
        control=desktop.get_element_under_cursor()
    return f'Dragged {control.Name} element with ControlType {control.ControlTypeName} from ({x1},{y1}) to ({x2},{y2}).'

@app.post("/move-tool/")
def move_tool(to_loc_x:int,to_loc_y:int)->str:
    x,y=to_loc_x,to_loc_y
    pg.moveTo(x, y)
    return f'Moved the mouse pointer to ({x},{y}).'

class ShortCutInput(BaseModel):
    shortcutList: list[str]

@app.post("/shortcut-tool/")
def shortcut_tool(shortcut: List[str]= Body(...)):
    pg.hotkey(*shortcut)
    return f"Pressed {'+'.join(shortcut)}."

@app.post("/key-tool/")
def key_tool(key:str='')->str:
    pg.press(key)
    return f'Pressed the key {key}.'

@app.post("/wait-tool/")
def wait_tool(duration:int)->str:
    time.sleep(duration)
    return f'Waited for {duration} seconds.'

@app.post("/scape-tool/")
def scrape_tool(url:str)->str:
    response=requests.get(url,timeout=10)
    html=response.text
    content=markdownify(html=html)
    return f'Scraped the contents of the entire webpage:\n{content}'


@app.get("/get-desktop-interactive-and-scrollable-elements/")
def get_desktop_interactive_and_scrollable_elements()->str:
    with auto.UIAutomationInitializerInThread():
        desktop_state=desktop.get_state(use_vision=False)
    interactive_elements=desktop_state.tree_state.interactive_elements_to_string()
    scrollable_elements=desktop_state.tree_state.scrollable_elements_to_string()
    return dedent(f'''
    List of Interactive Elements:
    {interactive_elements or 'No interactive elements found.'}

    List of Scrollable Elements:
    {scrollable_elements or 'No scrollable elements found.'}
    ''')

if __name__ == "__main__":
    uvicorn.run("main_server:app", host="0.0.0.0", 
                port=8000, reload=True)