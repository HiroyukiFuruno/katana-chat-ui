"""Run only declared official LLVM tools and retain every invocation."""

import os
from pathlib import Path
import subprocess

from artifacts import artifact, check_artifact, require, save_json
from io_paths import io_for, operation, io_method


class LLVM:
    def __init__(self, tools, output, *, io=None, executors=None):
        self.io = io_for(io)
        self.tools = tools
        self.executors=executors
        if executors is not None:
            from tool_authority import ToolAuthority
            require(isinstance(executors,ToolAuthority),"trusted installed LLVM capability required")
            executors.verify()
        self.output = Path(output)
        self.sequence = 0
        self.generated = {}
        self.mapping_search = self.output / "empty-build-id-search"
        self.io.physical(self.mapping_search).mkdir()

    @io_method
    def run(self, tool, arguments, label):
        self.sequence += 1
        stem = self.output / f"{self.sequence:03d}-{label}"
        stdout = stem.with_suffix(".stdout")
        stderr = stem.with_suffix(".stderr")
        argv = [str(self.executors.executable(tool) if self.executors is not None else self.io.physical(self.tools[tool]["path"])), *map(str, arguments)]
        environment = dict(os.environ)
        environment["DEBUGINFOD_URLS"] = ""
        environment["LLVM_PROFILE_FILE"] = str(self.io.physical(self.output / "unexpected-%p.profraw"))
        with self.io.physical(stdout).open("xb") as out, self.io.physical(stderr).open("xb") as err:
            result = subprocess.run(argv, stdout=out, stderr=err, env=environment, check=False)
        recorded = {"argv": argv, "exit": result.returncode, "stdout": artifact(stdout, io=self.io),
                    "stderr": artifact(stderr, io=self.io), "DEBUGINFOD_URLS": ""}
        command_path = stem.with_suffix(".command.json")
        save_json(command_path, recorded, io=self.io)
        for record in (recorded["stdout"], recorded["stderr"], artifact(command_path, io=self.io)):
            self.generated[record["path"]] = record
        if self.executors is not None:self.executors.verify()
        require(result.returncode == 0, f"LLVM failed ({result.returncode}): {label}")
        require(not self.io.physical(stderr).read_bytes(), f"LLVM diagnostic, including warning: {label}")
        return stdout

    @io_method
    def verify_outputs(self):
        for record in self.generated.values():
            check_artifact(record, io=self.io)

    @io_method
    def export(self, objects, ignore, label, profile=None, sources=None):
        arguments = ["export", "-format=text", "--check-binary-ids", "--debuginfod=false",
                     f"--debug-file-directory={self.io.physical(self.mapping_search)}"]
        if profile is None:
            arguments.append("--empty-profile")
        else:
            arguments.append(f"--instr-profile={self.io.physical(profile)}")
        for item in objects:
            arguments.extend(["--object", str(check_artifact(item, io=self.io))])
        arguments.extend(["--ignore-filename-regex", ignore])
        if sources is not None:
            require(sources, "empty explicit source scope")
            arguments.extend(["--sources", *sources])
        return self.run("llvm_cov", arguments, label)

    @io_method
    def merge(self, profiles, label):
        output = self.output / f"{label}.profdata"
        require(not self.io.physical(output).exists(), "merge output already exists")
        arguments = ["merge", "--failure-mode=any", "--sparse=false", "--num-threads=2",
                     "--output", self.io.physical(output), *[check_artifact(item, io=self.io) for item in profiles]]
        self.run("llvm_profdata", arguments, label)
        return output

    @io_method
    def records(self, profile, label, *, raw=False):
        from profiles import parse_records, validate_empty_raw_summary
        original=artifact(profile,io=self.io) if raw else None
        output=self.run("llvm_profdata",["show","--all-functions","--counts","--text",self.io.physical(profile)],label)
        text=self.io.physical(output).read_text()
        if raw:check_artifact(original,io=self.io)
        if not raw:return parse_records(text)
        if text:
            from profiles import record_entries, verify_merge
            entries=list(record_entries(text))
            if len({key for key,_ in entries})==len(entries):
                return dict(entries)
            require(Path(profile).suffix==".profraw","duplicate indexed identity")
            indexed=self.merge([original],f"{label}-single")
            records=self.records(indexed,f"{label}-indexed")
            check_artifact(original,io=self.io)
            verify_merge(({key:values} for key,values in entries),records)
            return records
        require(Path(profile).suffix==".profraw","empty indexed inventory forbidden")
        with self.io.physical(profile).open("rb") as stream:prefix=stream.read(16)
        require(prefix==bytes.fromhex("8172666f72706cff0b00000000000000"),"empty input is not the pinned LLVM 23 raw format")
        check_artifact(original,io=self.io)
        summary=self.run("llvm_profdata",["show","--binary-ids","--detailed-summary",self.io.physical(profile)],label+"-empty-summary")
        records=validate_empty_raw_summary(self.io.physical(summary).read_text())
        check_artifact(original,io=self.io)
        evidence=self.output/f"{self.sequence:03d}-{label}-validated-empty.json"
        save_json(evidence,{"raw":original,"record_text":artifact(output,io=self.io),
            "official_zero_summary":artifact(summary,io=self.io),"functions":0,
            "validation":"official-zero-function-raw-v1"},io=self.io)
        record=artifact(evidence,io=self.io);self.generated[record['path']]=record
        return records
