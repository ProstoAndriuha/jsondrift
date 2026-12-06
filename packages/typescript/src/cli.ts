import process from "node:process";
import { runCli } from "./cli-lib.js";

process.exitCode = runCli(process.argv.slice(2));
