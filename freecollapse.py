import argparse
import sys

# color consts
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
RESET = "\033[0m"

def parse_hex_list(s):  # 0x00-0x3C,0x5A --> [0, 1, 2, ..., 60, 90]
    parts = [p.strip() for p in s.split(',') if p.strip()]  # "0x00-0x3C,0x5A" --> ["0x00-0x3C", "0x5A"]
    vals = []
    seen = set()

    for p in parts:
        if '-' in p:  # if 0x10-0x20
            a, b = p.split('-')  # 0x10-0x20 --> 0x10, 0x20
            a_v, b_v = int(a, base=0), int(b, base=0)
            # validate that both ends of the range are valid bytes (0x00–0xFF)
            if not (0 <= a_v <= 0xFF and 0 <= b_v <= 0xFF and a_v <= b_v):
                raise argparse.ArgumentTypeError(f"Invalid range: '{p}'")
            for x in range(a_v, b_v + 1):
                if x not in seen:  # duplicate removal
                    seen.add(x)
                    vals.append(x)
        else:
            v = int(p, 0)
            if not 0 <= v <= 0xFF:
                raise argparse.ArgumentTypeError(f"Invalid byte: '{p}'")
            if v not in seen:
                seen.add(v)
                vals.append(v)

    if not vals:
        raise argparse.ArgumentTypeError("Empty range")
    return vals


def parse_index_list(s):
    parts = [p.strip() for p in s.split(',') if p.strip()]  # 1,3,5-7 --> [1, 3, 5, 6, 7]
    idxs = set()

    for p in parts:
        if '-' in p:  # if 2-4 for example
            a, b = p.split('-') # 2-4 --> 2, 4
            a_i, b_i = int(a, 0), int(b, 0)
            if a_i < 0 or b_i < 0 or a_i > b_i:
                raise argparse.ArgumentTypeError(f"Invalid range: '{p}'")
            for x in range(a_i, b_i + 1):
                idxs.add(x)
        else:
            v = int(p, 0)
            if v < 0:
                raise argparse.ArgumentTypeError(f"Invalid index: '{p}'")
            idxs.add(v)

    return sorted(idxs)


def generate_payloads(text, bytes_list, per_index=None, indices=None, encode='none', verbose=False):
    L = len(text)
    # use all positions if no indices specified (if user entered index, use it. else use all positions)
    positions = indices if indices else range(0, L + 1)
    # only keep indices that are within bounds (filter invalid indexes)
    positions = [i for i in positions if 0 <= i <= L]

    for idx in positions:  # loop on indexes
        count = 0
        for b in bytes_list:  
            # loop on bytes lists (like 88, 89, 90)
            # insert as %HH if url encoding is on, otherwise insert raw character
            # insert = ('%%%02X' % b) if encode == 'url' else chr(b)
            # in this part we build the 'thing' we want to insert to specified index
            # about this part: ('%%%02X' % b) -> its just a string formatting trick for decimal to hex.
            # %X means convert to hex
            # also 0 means if its less than one digit, add a 0 prefix and 2 means at least two digits for this format
            # for example output of %02X for a decimal like 65 would be '41'
            # we also need the '%' itself for url encoding and we have to use a second % to escape it.
            # so the final format is: '%%%02X'
            # '%%%02X' % 65 --> %41
            # we can also write this with fstrings: f"%{b:02X}" (b is our decimal in this example)

            if encode == "url":
                insert = ('%%%02X' % b) if encode == 'url' else chr(b)
            elif encode == "html":
                insert = f"&#x{b:02X};"
            elif encode == "unicode":
                insert = f"\\u00{b:02X}"
            else:
                insert = chr(b)

            # verbose condition here
            if verbose:
                print(
                    f"{GREEN}[{idx}]{RESET} "
                    f"{CYAN}{encode}{RESET} "
                    f"0x{b:02X} "
                    f"{YELLOW}{repr(text)} -> {repr(text[:idx] + insert + text[idx:])}{RESET}",
                    file=sys.stderr,
                )

            yield text[:idx] + insert + text[idx:]

            count += 1
            # stop at this position if per_index limit is reached
            if per_index is not None and count >= per_index:
                break


def main():
    p = argparse.ArgumentParser(description='Freecollapse: byte-insertion payload generator') # create parser object (related to argparse library, so when the users enters: python3 freecollapse.py --help, they can see the options)
    group = p.add_mutually_exclusive_group(required=True) # (only one of members per this group)
    group.add_argument('-t', '--text', help='Input text inline') # for example -t and -f cant be used at the same time
    group.add_argument('-f', '--file', help='Input file (one string per line, UTF-8)')
    p.add_argument('-r', '--range', required=True, type=parse_hex_list,
                   help='Byte range or list. Example: 0x00-0x3C or 0x5B,0x5C') # argparse gives this to parse_hex_list and parse_hex_list output will be saved in args.range
    p.add_argument('-i', '--indices', type=parse_index_list, default=None,
                   help='Insertion positions. Example: 1,3,5 or 1-3. Use 0 for before first character.') # same idea as range, but default is None
    p.add_argument('-p', '--per-index', type=int, default=None,
                   help='Max payloads per position') # limits payload insertion per index
    p.add_argument('-o', '--output', help='Output file (also prints to terminal)')
    p.add_argument('--encode', choices=['none', 'url', 'html', 'unicode'], default='none',
                   help='Percent-encode inserted bytes as %%HH') # encode types: url encoded or plain text?
    p.add_argument('-v', '--verbose', action='store_true', help='Show generated payload information') # verbose mode

    args = p.parse_args()
    # after this line (based on the names we just set) we will have:
    # args.text
    # args.range
    # args.indices
    # args.per_index
    # args.output
    # args.encode

    out_fp = open(args.output, "wb") if args.output else None
    # why write binary? this is going too far for a simple script but python terminal has two layers:
    # print --> string
    # buffer --> bytes
    # we could handle all this with print but since our payloads may contain non-printable bytes, print can ruin them.

    def write(payload):  # payload is the generated string
        # encode payload as UTF-8 bytes and write to stdout
        data = payload.encode('utf-8') + b'\n'  # "A" --> b"A" --> b"A"\n
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()  # send everything in buffer to stdout right now.
        if out_fp:
            out_fp.write(data)  # write in file
            out_fp.flush()  # save immediately

    if args.file:
        # process the input file line by line
        with open(args.file, 'r', encoding='utf-8', errors='replace') as fh:
            for line in fh:
                line = line.rstrip('\n')
                for pl in generate_payloads(line, args.range, args.per_index, args.indices, args.encode, args.verbose):
                    write(pl)
    else:
        for pl in generate_payloads(args.text, args.range, args.per_index, args.indices, args.encode, args.verbose):
            write(pl)

    if out_fp:
        out_fp.close()
        print(f'\nWrote payloads to: "{args.output}"', file=sys.stderr) # to avoid errors ruin the payloads file


if __name__ == '__main__':
    print(GREEN + r"""                                                                                                      
                                                                                                                        
        ███████╗██████╗ ███████╗███████╗ ██████╗ ██████╗ ██╗     ██╗      █████╗ ██████╗ ███████╗███████╗
        ██╔════╝██╔══██╗██╔════╝██╔════╝██╔════╝██╔═══██╗██║     ██║     ██╔══██╗██╔══██╗██╔════╝██╔════╝
        █████╗  ██████╔╝█████╗  █████╗  ██║     ██║   ██║██║     ██║     ███████║██████╔╝███████╗█████╗  
        ██╔══╝  ██╔══██╗██╔══╝  ██╔══╝  ██║     ██║   ██║██║     ██║     ██╔══██║██╔═══╝ ╚════██║██╔══╝  
        ██║     ██║  ██║███████╗███████╗╚██████╗╚██████╔╝███████╗███████╗██║  ██║██║     ███████║███████╗
        ╚═╝     ╚═╝  ╚═╝╚══════╝╚══════╝ ╚═════╝ ╚═════╝ ╚══════╝╚══════╝╚═╝  ╚═╝╚═╝     ╚══════╝╚══════╝
                                freecollapse version 1.0 
                                        by abysseraphim <3
                                                                                                                        
    """ + RESET)
    main()
