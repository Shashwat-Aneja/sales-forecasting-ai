from io import BytesIO,StringIO
import gzip,hashlib
import pytest
import forecast as m

@pytest.mark.parametrize('encoding',['utf-8','utf-8-sig','utf-16','utf-16-be'])
def test_bom_detection_composes_with_schema_projection_and_digest(encoding):
    text=' A ,B,extra\nü,2,x\n';raw=text.encode(encoding)
    if encoding=='utf-16-be':raw=b'\xfe\xff'+raw
    stream=BytesIO(raw)
    frame=m._read_csv_input(stream,encoding='detect',max_bytes=len(raw),expected_sha256=hashlib.sha256(raw).hexdigest(),strip_headers=True,casefold_headers=True,input_columns=['a'],expected_columns=[' A ','B','extra'])
    assert frame.a.tolist()==['ü'] and not stream.closed

def test_detection_restores_nonzero_position_with_short_provider_reads():
    class Short(BytesIO):
        def read(self,n=-1):return super().read(min(n,1) if n>=0 else n)
    stream=Short(b'prefix'+b'\xef\xbb\xbfa,b\n1,2\n');stream.seek(6)
    assert m._detect_csv_encoding(stream)=='utf-8-sig' and stream.tell()==6

@pytest.mark.parametrize('encoding',['utf-32-le','utf-32-be'])
def test_unsupported_utf32_bom_rejects_before_pandas_and_rewinds(encoding,monkeypatch):
    bom=b'\xff\xfe\x00\x00' if encoding.endswith('le') else b'\x00\x00\xfe\xff'
    stream=BytesIO(bom+'a,b\n1,2\n'.encode(encoding))
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('reject unsupported encoding before pandas'))
    with pytest.raises(ValueError,match='UTF-32'):m._read_csv_input(stream,encoding='detect')
    assert stream.tell()==0 and not stream.closed

@pytest.mark.parametrize('source',[StringIO('a,b\n1,2\n'),'https://example.invalid/input.csv'])
def test_detection_rejects_text_streams_and_urls_without_pandas(source,monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('do not infer encoding through pandas/network'))
    with pytest.raises(ValueError,match='seekable binary'):m._read_csv_input(source,encoding='detect')
    if hasattr(source,'tell'):assert source.tell()==0 and not source.closed

def test_cli_detects_encoding_after_compression_on_opened_descriptor(tmp_path,monkeypatch):
    raw='a,b\nü,2\n'.encode('utf-16');path=tmp_path/'supplier.dat';path.write_bytes(gzip.compress(raw))
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append(frame.a.tolist());return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    try:m.main([str(path),'--encoding','detect','--input-compression','detect'])
    except SystemExit:pass
    assert seen==[['ü']]

def test_no_bom_uses_utf8_without_guessing_legacy_code_pages():
    with pytest.raises(UnicodeError):m._read_csv_input(BytesIO(b'a\n\xe9\n'),encoding='detect')

@pytest.mark.parametrize('error',[EOFError('truncated'),m.zlib.error('deflate'),m.lzma.LZMAError('xz')])
def test_prefix_decompression_errors_are_normalized_and_stream_position_restores(error):
    class Broken(BytesIO):
        def read(self,n=-1):raise error
    stream=Broken(b'prefix');stream.seek(2)
    with pytest.raises(ValueError,match='corrupt or incomplete'):m._detect_csv_encoding(stream)
    assert stream.tell()==2 and not stream.closed

@pytest.mark.parametrize('kind',['short-gzip','truncated-gzip','invalid-deflate','truncated-xz'])
def test_real_compressed_detection_errors_use_normal_cli_error_status(tmp_path,kind,capsys):
    if kind=='short-gzip':suffix,raw='.gz',b'\x1f\x8b'
    elif kind=='truncated-gzip':suffix,raw='.gz',gzip.compress(b'a')[:-5]
    elif kind=='invalid-deflate':suffix,raw='.gz',gzip.compress(b'a')[:10]+b'\xff'*10
    else:suffix,raw='.xz',m.lzma.compress(b'a')[:20]
    path=tmp_path/('bad.csv'+suffix);path.write_bytes(raw)
    with pytest.raises(ValueError,match='corrupt or incomplete'):m._read_csv_input(path,encoding='detect')
    assert m.main([str(path),'--encoding','detect'])==1
    assert 'corrupt or incomplete' in capsys.readouterr().out
