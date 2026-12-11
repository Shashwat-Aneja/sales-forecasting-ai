import stat,zipfile
import pytest
import forecast as m

@pytest.mark.parametrize('kind',[stat.S_IFLNK,stat.S_IFIFO,stat.S_IFCHR,stat.S_IFBLK,stat.S_IFSOCK,stat.S_IFDIR])
def test_unix_special_zip_members_are_rejected_before_member_open(tmp_path,kind,monkeypatch):
    path=tmp_path/'input.zip';info=zipfile.ZipInfo('input.csv');info.create_system=3;info.external_attr=(kind|0o644)<<16
    with zipfile.ZipFile(path,'w') as archive:archive.writestr(info,'a,b\n1,2\n')
    monkeypatch.setattr(zipfile.ZipFile,'open',lambda *a,**kw:pytest.fail('reject special metadata before member open'))
    with pytest.raises(ValueError,match='regular file'):m._read_csv_input(path)

@pytest.mark.parametrize('system,mode',[(3,stat.S_IFREG|0o644),(3,0o600),(0,0),(0,stat.S_IFLNK|0o777)])
def test_regular_and_unspecified_file_types_and_dos_metadata_remain_compatible(tmp_path,system,mode):
    path=tmp_path/'input.zip';info=zipfile.ZipInfo('subdir/input.csv');info.create_system=system;info.external_attr=mode<<16
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr('subdir/','');archive.writestr(info,'a,b\n1,2\n')
    frame=m._read_csv_input(path)
    assert frame.iloc[0].tolist()==[1,2]
