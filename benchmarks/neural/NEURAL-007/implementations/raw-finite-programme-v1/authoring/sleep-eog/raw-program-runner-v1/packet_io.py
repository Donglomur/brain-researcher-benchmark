"""Bounded raw-training packet/joins; no EDF, target selection or model calls."""
import hashlib
import io
import json
import math
import os
from pathlib import Path
import stat
import zipfile
import numpy as np

CASES = (("train-001",2630),("train-002",2740),("train-003",2690),
         ("train-004",2740),("train-005",2740),("train-006",2750))
CHANNELS = ["EEG Fpz-Cz","EEG Pz-Oz","EOG horizontal"]
CLOCK = ["elapsed_hours","wall_clock_sin","wall_clock_cos"]
FEATURES = ["delta_mean_relative","theta_mean_relative","alpha_mean_relative",
            "sigma_mean_relative","beta_mean_relative","log_variance_volts2"]
RAW_NAMES = {"manifest.json","signals.npy","clock.npz"}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    out = {}
    for key,value in pairs:
        need(key not in out,"duplicate JSON key")
        out[key] = value
    return out


def fingerprint(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_nlink)


def ordinary(path, cap, readonly=True):
    path = Path(path)
    need(path.is_absolute() and all(not p.is_symlink() for p in (path,*path.parents)),"ordinary absolute path")
    s = path.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and 0 < s.st_size <= cap,"bounded ordinary file")
    need(not readonly or not s.st_mode & 0o222,"sealed read-only file")
    return s


def digest(path, cap, readonly=True):
    before = ordinary(path,cap,readonly)
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        need(fingerprint(os.fstat(stream.fileno())) == fingerprint(before),"opened exact file")
        for block in iter(lambda:stream.read(1048576),b""):
            h.update(block)
        need(fingerprint(os.fstat(stream.fileno())) == fingerprint(before),"stable opened file")
    need(fingerprint(Path(path).stat()) == fingerprint(before),"stable file path")
    return {"bytes":before.st_size,"sha256":h.hexdigest()}


def locked(path, lock, cap, readonly=True):
    need(type(lock) is dict and set(lock)=={"bytes","sha256"},"exact file lock")
    need(digest(path,cap,readonly)==lock,"exact file byte identity")
    return lock


def json_read(path, cap=131072, readonly=True):
    before=ordinary(path,cap,readonly)
    body=Path(path).read_bytes()
    need(len(body)==before.st_size and fingerprint(Path(path).stat())==fingerprint(before),"stable bounded JSON")
    return json.loads(body.decode("utf-8"),object_pairs_hook=unique,
                      parse_constant=lambda x:(_ for _ in ()).throw(ValueError("nonfinite JSON")))


def manifest(case_id,n):
    need(type(case_id) is str and (case_id,n) in CASES + (("development-001",2780),("development-002",2670))
         and type(n) is int and 1<=n<=5000,"anonymous training geometry")
    return {"schema_version":"sleep-signal-v1","case_id":case_id,"channel_order":CHANNELS,
            "sample_rate_hz":100,"units":"V","epoch_seconds":30,"epoch_count":n,
            "signal_dtype":"<f8","signal_shape":[3,n*3000],"clock_feature_names":CLOCK}


def header(stream, size, shape, kinds, max_itemsize=256, exact_dtype=None):
    version=np.lib.format.read_magic(stream)
    need(version in ((1,0),(2,0)),"NPY version")
    read=np.lib.format.read_array_header_1_0 if version==(1,0) else np.lib.format.read_array_header_2_0
    got,fortran,dt=read(stream,max_header_size=4096)
    need(got==shape and not dt.hasobject and dt.kind in kinds and 0<dt.itemsize<=max_itemsize,
         "NPY dtype and geometry")
    need(exact_dtype is None or dt==np.dtype(exact_dtype),"exact NPY dtype")
    need(stream.tell()+math.prod(shape)*dt.itemsize==size,"exact NPY body length")
    return fortran,dt


def npz_read(path,lock,spec,cap=2000000):
    locked(path,lock,cap)
    body=Path(path).read_bytes()
    need(len(body)==lock["bytes"] and hashlib.sha256(body).hexdigest()==lock["sha256"],"exact NPZ read")
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        rows=z.infolist()
        need(not z.comment and len(rows)==len(spec) and len({r.filename for r in rows})==len(rows)
             and {r.filename for r in rows}=={k+".npy" for k in spec},"exact NPZ members")
        need(sum(r.file_size for r in rows)<=cap,"NPZ expanded byte cap")
        for r in rows:
            need(r.compress_type==zipfile.ZIP_STORED and r.compress_size==r.file_size
                 and not r.flag_bits & 9 and not r.comment and not r.is_dir()
                 and stat.S_IFMT(r.external_attr>>16) in (0,stat.S_IFREG),"stored ordinary NPZ member")
            shape,kinds,exact=spec[r.filename[:-4]]
            with z.open(r) as stream:
                header(stream,r.file_size,shape,kinds,exact_dtype=exact)
    with np.load(io.BytesIO(body),allow_pickle=False,max_header_size=4096) as z:
        return {k:z[k] for k in spec}


def canonical_ids(case,n):
    return np.asarray([case+"/"+f"{i:05d}" for i in range(n)])


def raw_packet(root,case,n,locks,tick=lambda:None):
    root=Path(root)
    need(root.is_dir() and not root.is_symlink(),"packet directory")
    need({p.name for p in root.iterdir()}==RAW_NAMES,"three-file raw allowlist")
    need(type(locks) is dict and set(locks)==RAW_NAMES,"three raw locks")
    caps={"signals.npy":n*72000+1024,"clock.npz":n*32+2048,"manifest.json":4096}
    for name in sorted(RAW_NAMES):
        tick();locked(root/name,locks[name],caps[name])
    need(json_read(root/"manifest.json",4096)==manifest(case,n),"exact anonymous manifest")
    with (root/"signals.npy").open("rb") as f:
        fortran,_=header(f,locks["signals.npy"]["bytes"],(3,n*3000),"f",exact_dtype="<f8")
        need(not fortran,"C-order raw signal")
    clock=npz_read(root/"clock.npz",locks["clock.npz"],
        {"epoch_start_seconds":((n,),"f","<f8"),"clock_features":((n,3),"f","<f8")},caps["clock.npz"])
    starts,features=clock["epoch_start_seconds"],clock["clock_features"]
    need(np.array_equal(starts,np.arange(n,dtype=np.float64)*30) and np.isfinite(features).all()
         and np.array_equal(features[:,0],starts/3600),"full chronological clock")
    values=np.load(root/"signals.npy",mmap_mode="r",allow_pickle=False,max_header_size=4096)
    count=0
    try:
        for left in range(0,n*3000,64*3000):
            tick();block=values[:,left:min(left+64*3000,n*3000)]
            need(np.isfinite(block).all(),"finite raw samples");count+=block.size
        del block
    finally:
        del values
    need(count==n*9000,"complete raw sample coverage")
    return starts,features,count


def joined_values(case,n,starts,clock,labels,features,cache):
    ids=canonical_ids(case,n)
    need(np.array_equal(labels["epoch_id"],ids) and np.array_equal(features["epoch_id"],ids)
         and np.array_equal(cache["epoch_id"],ids),"complete canonical joined IDs")
    y,mask=labels["stage"],labels["score_mask"]
    need(y.shape==(n,) and y.dtype.kind in "iu" and mask.shape==(n,) and mask.dtype.kind=="b"
         and np.isin(y,[-1,0,1,2,3,4]).all() and np.array_equal(mask,y>=0),"training labels and validity mask")
    need(features["epoch_start_seconds"].dtype==starts.dtype and features["epoch_start_seconds"].shape==starts.shape
         and features["epoch_start_seconds"].tobytes()==starts.tobytes(),"byte-exact elapsed clock")
    need(features["clock_features"].dtype==clock.dtype and features["clock_features"].shape==clock.shape
         and features["clock_features"].tobytes()==clock.tobytes(),"byte-exact wall clock")
    need(np.array_equal(features["channels"],CHANNELS) and np.array_equal(features["feature_names"],FEATURES)
         and int(features["sample_rate_hz"])==100 and int(features["epoch_seconds"])==30,"feature schema identity")
    need(features["signal_features"].shape==(n,3,6) and np.isfinite(features["signal_features"]).all(),"complete finite feature geometry")
    return {"case_id":case,"epochs":n,"valid_label_epochs":int(mask.sum()),
            "unknown_or_movement_epochs":int((~mask).sum()),"all_ids_equal":True,"clocks_bit_equal":True}


def label_spec(n):
    return {"epoch_id":((n,),"U",None),"stage":((n,),"iu",None),"score_mask":((n,),"b",None)}


def feature_spec(n):
    return {"epoch_id":((n,),"U",None),"epoch_start_seconds":((n,),"f","<f8"),
            "clock_features":((n,3),"f","<f8"),"signal_features":((n,3,6),"f","<f8"),
            "channels":((3,),"U",None),"feature_names":((6,),"U",None),
            "sample_rate_hz":((),"iu",None),"epoch_seconds":((),"iu",None)}
