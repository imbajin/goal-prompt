"""对照组证据检查和判分材料来源标识清理。"""

import hashlib
from pathlib import Path
import re
import shlex


def filename_discovery(command):
    """Only metadata commands; never exempt file-content reads or shell expansion."""
    try:
        outer=shlex.split(command)
        if len(outer)!=3 or Path(outer[0]).name not in ('bash','sh') or outer[1] not in ('-lc','-c'):return False
        body=outer[2]
        if any(c in body for c in ('$','`','<','>')):return False
        lexer=shlex.shlex(body.replace('\n',';'),posix=True,punctuation_chars='|&;');lexer.whitespace_split=True
        # Do not let a shell comment swallow a later command after newline
        # normalization. Keeping comment text is conservative for this exemption.
        lexer.commenters=''
        pieces=[[]]; separators=[]
        for token in lexer:
            if token in ('&&','||','|',';'):separators.append(token);pieces.append([])
            elif token and all(c in '|&;' for c in token):return False
            else:pieces[-1].append(token)
        for index,part in enumerate(pieces):
            if not part:return False
            name=part[0];args=part[1:]
            if name=='pwd' and not args:continue
            if name=='ls':continue
            if name=='rg' and args and args[0]=='--files':
                rest=args[1:]
                if len(rest)%2==0 and all(rest[i] in ('-g','--glob') for i in range(0,len(rest),2)):continue
            if name=='find' and all(not a.startswith('-') or a in ('-name','-iname','-o','-a','-maxdepth','-mindepth','-type','-print') for a in args):continue
            if name=='head' and all(a.lstrip('-').isdigit() or a=='-n' for a in args):continue
            if name=='sort' and not args:continue
            # Only a numeric print range over metadata from the preceding pipe.
            # No filename, extra expression, read/write/exec, or shell expansion.
            if name=='sed' and index and separators[index-1]=='|' and len(args)==2 and args[0]=='-n' and re.fullmatch(r'[1-9][0-9]*(?:,[1-9][0-9]*)?p',args[1]):continue
            return False
        return bool(pieces)
    except ValueError:return False

def redact(text):
    # Remove only instruction-source identity. Business quantities, relative
    # references, requirements and uncertainty remain verbatim.
    # ASCII identifiers next to Chinese text still reveal the source. Unicode
    # word boundaries treat those scripts as a single word and miss the label.
    left=r'(?<![A-Za-z0-9_])';right=r'(?![A-Za-z0-9_])'
    instruction=left+r'(?:goal-prompt|SKILL\.md|skills?)'+right
    model=left+r'(?:gpt[- ]?6[A-Za-z0-9_.-]*(?:\s+(?:luna|sol|terra|astra))?|6(?:\.\d+)?[- ](?:luna|sol|terra|astra))'+right
    arm=left+r'(?:with|without)[_-]skills?'+right
    rules=[('host_source_path',r'/Users/[^\s`\"\'<>，。；]+','[本地源路径已隐藏]'),
           ('temporary_host_path',r'/var/folders/[^\s`\"\'<>，。；]+','[临时源路径已隐藏]'),
           ('instruction_source_path',r'/workspace/\.codex/skills/[^\s`\"\'<>，。；]+','[控制资料来源]'),
           # Arm names must be removed before their "skill" component; otherwise
           # a hyphenated label leaves an identifying with-/without- prefix.
           ('arm_identity',r'(?i)(?:'+left+r'arm'+right+r'|实验臂|版本臂)\s*[:=]\s*(?:before|current|candidate|(?:with|without)[_-]skills?)'+right+r'|'+arm,'[实验标识已隐藏]'),
           ('instruction_identity',r'(?i)'+instruction+r'|技能','[控制规则]'),
           ('model_identity',r'(?i)'+model,'[模型标识已隐藏]')]
    changes=[];out=text
    for name,pattern,replacement in rules:
        matches=list(re.finditer(pattern,out))
        if matches:
            changes.append({'rule':name,'input_sha256':hashlib.sha256(out.encode()).hexdigest(),'matches':[{'start':m.start(),'end':m.end(),'original':m.group()} for m in matches],'replacement':replacement})
            out=re.sub(pattern,replacement,out)
    if re.search(r'(?i)'+instruction+'|'+model+'|'+arm+r'|/Users/|/var/folders/',out):
        raise ValueError("脱敏后仍有来源身份")
    return out,changes
