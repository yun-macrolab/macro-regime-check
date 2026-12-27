"""Embed the receiver's pure validator in the existing browser asset, without new network access."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = '// BEGIN GENERATED PUBLIC CONTRACT\n'
END = '// END GENERATED PUBLIC CONTRACT\n'

def block():
    service = ROOT / 'services' / 'macro-evening-feed'
    editorial = (service / 'editorial.mjs').read_text(encoding='utf-8').replace('export function ', 'function ')
    feed = (service / 'feed.mjs').read_text(encoding='utf-8').split('export async function authenticate')[0]
    feed = feed.replace("import {validateV2} from './editorial.mjs';\n", '').replace('export const ', 'const ').replace('export function ', 'function ')
    return START + 'var EveningFeedContract = (() => {\n' + editorial + '\n' + feed + '\nreturn {validate,validatePublic};\n})();\n' + END

if __name__ == '__main__':
    target = ROOT / 'site' / 'evening_desk.js'
    text = target.read_text(encoding='utf-8')
    if text.startswith(START):
        text = text.split(END, 1)[1]
    target.write_text(block() + text, encoding='utf-8', newline='\n')
