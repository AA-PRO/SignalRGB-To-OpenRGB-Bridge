"""Interactive Torrent wiring check. Quit SignalRGB first. No saved profile changes."""
from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

def pattern(sizes, single=None):
    groups = [(12,(130,0,0)), (12,(0,0,130)), (6,(0,110,0)),
              (6,(130,45,0)), (6,(110,0,110)), (7,(65,65,65))]
    if single is not None:
        return [RGBColor(*((90,90,90) if i == single else (0,0,0)))
                for i in range(1, sum(sizes)+1)]
    if sizes != [24,25]:
        return [RGBColor(*color) for n,color in zip(sizes,[(120,0,0),(0,0,120)]) for _ in range(n)]
    return [RGBColor(*color) for n,color in groups for _ in range(n)]

def main():
    client = OpenRGBClient('127.0.0.1', 6742, name='Torrent wiring check')
    boards = [d for d in client.devices if 'B850 MAX GAMING WIFI W' in d.name.upper()]
    if len(boards) != 1:
        raise SystemExit('Expected one ASUS B850 MAX GAMING WIFI W. Found: '+str([d.name for d in client.devices]))
    board = boards[0]
    zones = [(z.name,len(z.leds)) for z in board.zones if z.leds]
    print(board.name, zones, flush=True)
    sizes = [n for _,n in zones]
    if [name for name,_ in zones] != ['Addressable RGB Header 1','Addressable RGB Header 3'] or sum(sizes)!=len(board.leds):
        raise SystemExit('Unexpected zones. No changes made. Please share the printed list.')
    old = board.active_mode
    colors = list(board.colors)
    count = sum(sizes)
    print('Header 1: 1 through',sizes[0], '  Header 3:',sizes[0]+1,'through',count)
    if sizes == [24,25]:
        print('Testing groups: red, blue / green, orange, purple, white.')
    else:
        print('Different sizes. Testing whole headers: red / blue.')
    try:
        board.set_mode('Direct')
        index = None
        while True:
            board.set_colors(pattern(sizes,index),fast=True)
            print('Showing',index or 'groups')
            cmd = input('Number = one LED, Enter = next, g = groups, q = finish: ').strip().lower()
            if cmd == 'q':
                break
            if cmd == 'g':
                index = None
            elif not cmd:
                index = (index or 0)%count+1
            elif cmd.isdecimal() and 1 <= int(cmd) <= count:
                index = int(cmd)
    finally:
        try:
            if len(colors)==count:
                board.set_colors(colors,fast=True)
        finally:
            board.set_mode(old)

if __name__ == '__main__':
    main()
