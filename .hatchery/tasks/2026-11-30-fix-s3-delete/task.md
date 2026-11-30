# Task: fix-s3-delete

**Status**: in-progress
**Branch**: fix-s3-delete
**Created**: 2026-11-30 09:23

## Objective

S3 bulk delete through the proxy is broken.

 Sandbox S3 bulk deletion returns 403 while single-object deletion succeeds.

 Using the same credentials, SDK and permitted s3://seekr-ml-taw/seekr-chain/ prefix:

 1. Create/read a test object → succeeds.
 2. sfs.delete(directory_prefix) → S3 DeleteObjects, HTTP 403.
 3. sfs.delete(object_path) → S3 DeleteObject, succeeds.

 The same bulk-delete failure blocks MLflow integration-test cleanup despite [READ, LIST, WRITE, DELETE].

 Check sandbox handling of POST /<bucket>?delete: parse the XML object keys and authorize each full object path as DELETE, rather than treating it as a generic POST/WRITE or
 bucket-level operation.

 The probe is cleaned up. Proxy handling is strongly implicated, but logs haven’t confirmed the exact rejection branch.

## Agreed Plan

*(To be filled in after planning discussion)*

## Progress Log

*(Steps will appear here once the plan is agreed)*

## Summary

*(Fill in on completion — then remove Agreed Plan and Progress Log above.
Cover: key decisions made, patterns established, files changed, gotchas,
and anything a future agent working in this repo should know.)*
