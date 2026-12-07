import gzip,bz2,lzma,zipfile,hashlib
from io import BytesIO
import pytest
import forecast as m

@pytest.mark.parametrize('kind',['plain','gzip','bz2','xz','zip'])
def test_magic_detection_ignores_suffix_and_keeps_admission_contract(tmp_path,kind):
    raw='cafe\u0301,value\nNA,2\n'.encode('utf-16')
    encoded={'plain':lambda x:x,'gzip':gzip.compress,'bz2':bz2.compress,'xz':lzma.compress}
    if kind=='zip':
        buffer=BytesIO()
        with zipfile.ZipFile(buffer,'w') as z:z.writestr('input.csv',raw)
        data=buffer.getvalue()
    else:data=encoded[kind](raw)
    path=tmp_path/'misleading.gz';path.write_bytes(data)
    frame=m._read_csv_input(path,compression='detect',encoding='utf-16',normalize_headers=True,keep_na_text=True,max_bytes=len(raw),expected_sha256=hashlib.sha256(raw).hexdigest())
    assert frame.columns.tolist()==['café','value'] and frame.iloc[0].tolist()==['NA',2]

def test_detection_does_not_consume_caller_streams():
    source=BytesIO(gzip.compress(b'a,b\n1,2\n'))
    with pytest.raises(ValueError,match='local file'):m._read_csv_input(source,compression='detect')
    assert source.tell()==0 and not source.closed

def test_cli_composes_magic_detection_unicode_headers_and_na_tokens(tmp_path,monkeypatch):
    path=tmp_path/'supplier.bin';path.write_bytes(gzip.compress('cafe\u0301,b\nMISSING,2\n'.encode('utf-16')))
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append((frame.columns.tolist(),bool(frame.iloc[:,0].isna().all())));return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    args=[str(path),'--input-compression','detect','--encoding','utf-16','--normalize-headers','--keep-na-text','--na-value','MISSING']
    try:m.main(args)
    except SystemExit:pass
    assert seen==[(['café','b'],True)]
