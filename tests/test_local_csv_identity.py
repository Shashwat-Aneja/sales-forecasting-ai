import os,gzip
import pytest
from forecast import _read_csv_input

@pytest.mark.skipif(not hasattr(os,'mkfifo') or not hasattr(os,'O_NONBLOCK'),reason='requires POSIX FIFO')
def test_fifo_rejected_without_a_writer(tmp_path):
    source=tmp_path/'input';os.mkfifo(source)
    with pytest.raises(ValueError,match='regular file'):_read_csv_input(source)
    with pytest.raises(ValueError,match='regular file'):_read_csv_input(source,max_bytes=128)

def test_path_replacement_cannot_bypass_checked_header(tmp_path,monkeypatch):
    import forecast
    source=tmp_path/'input.csv';source.write_text('a,b\n1,2\n')
    replacement=tmp_path/'replacement';replacement.write_text('a,a\n9,9\n')
    original=forecast._reject_duplicate_headers
    def check(*args,**kwargs):
        original(*args,**kwargs)
        replacement.replace(source)
    monkeypatch.setattr(forecast,'_reject_duplicate_headers',check)
    result=_read_csv_input(source)
    assert result.columns.tolist()==['a','b'] and result.iloc[0].tolist()==[1,2]

def test_compressed_path_still_uses_one_owned_source(tmp_path):
    source=tmp_path/'input.csv.gz';source.write_bytes(gzip.compress(b'a,b\n1,2\n'))
    assert len(_read_csv_input(source))==1


@pytest.mark.parametrize('compressed',[False,True])
@pytest.mark.parametrize('budget',[None,128])
def test_home_relative_paths_expand_before_descriptor_open(tmp_path,monkeypatch,compressed,budget):
    import forecast
    source=tmp_path/('input.csv.gz' if compressed else 'input.csv')
    raw=b'a,b\n1,2\n'
    source.write_bytes(gzip.compress(raw) if compressed else raw)
    original=forecast.os.path.expanduser
    def expand(path):
        return str(tmp_path/path[2:]) if path.startswith('~/') else original(path)
    monkeypatch.setattr(forecast.os.path,'expanduser',expand)
    frame=_read_csv_input('~/'+source.name,**({'max_bytes':budget} if budget is not None else {}))
    assert frame.columns.tolist()==['a','b'] and frame.iloc[0].tolist()==[1,2]
