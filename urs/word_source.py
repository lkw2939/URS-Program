"""Local Word-to-PDF preparation. No model calls and no text-only fallback."""
import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024
WORD_MIMES = {'.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
              '.doc': 'application/msword'}


class WordSourceError(ValueError):
    """Safe, fixed upload messages; never includes converter output or document text."""


def converter():
    return shutil.which('libreoffice') or shutil.which('soffice')


def capabilities():
    available = bool(converter())
    return {'word_available': available, 'extensions': ['.pdf', '.docx', '.doc']}


def to_pdf(payload, suffix):
    if suffix == '.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                if 'word/document.xml' not in archive.namelist() or '[Content_Types].xml' not in archive.namelist():
                    raise ValueError('not Word')
                entries = archive.infolist()
                if len(entries) > 10000 or sum(entry.file_size for entry in entries) > 200 * 1024 * 1024:
                    raise ValueError('expanded document too large')
                if any('vbaProject' in entry.filename for entry in entries):
                    raise ValueError('macros not supported')
        except (ValueError, zipfile.BadZipFile) as exc:
            raise WordSourceError('올바른 Word .docx 파일이 아닙니다. 암호·매크로가 없는 문서로 저장해 주세요.') from exc
    elif suffix != '.doc' or not payload.startswith(bytes.fromhex('d0cf11e0a1b11ae1')):
        raise WordSourceError('올바른 Word .doc 파일이 아닙니다. .docx 또는 PDF로 저장해 주세요.')
    binary = converter()
    if not binary:
        raise WordSourceError('서버에 Word 변환 도구가 없습니다. 관리자에게 LibreOffice 설치를 요청하거나 PDF로 등록해 주세요.')
    with tempfile.TemporaryDirectory(prefix='urs-word-') as folder:
        root = Path(folder)
        source = root / ('source' + suffix)
        source.write_bytes(payload)
        output = root / 'pdf'
        output.mkdir()
        try:
            result = subprocess.run([binary, '-env:UserInstallation=' + (root / 'profile').as_uri(),
                                     '--headless', '--nologo', '--nodefault', '--nofirststartwizard',
                                     '--convert-to', 'pdf:writer_pdf_Export', '--outdir', str(output), str(source)],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=120, check=False)
        except subprocess.TimeoutExpired as exc:
            raise WordSourceError('Word의 PDF 변환이 120초 안에 끝나지 않았습니다. 파일은 등록되지 않았습니다. PDF로 저장해 등록해 주세요.') from exc
        except OSError as exc:
            raise WordSourceError('서버의 Word 변환 도구를 실행할 수 없습니다. 관리자에게 확인해 주세요.') from exc
        target = output / 'source.pdf'
        if result.returncode or not target.is_file() or not 0 < target.stat().st_size <= MAX_BYTES:
            raise WordSourceError('Word를 PDF로 변환하지 못했습니다. 암호를 해제하고, 변환 PDF가 20MB 이하인지 확인해 주세요.')
        return target.read_bytes()
