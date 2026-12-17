export const title = "PathGuard：无文件级权限下的五道防线模型";

export const state = (v) => {
  if (v.mainTest === "TamperedByDev") {
    return "💥 main 测试被 dev 篡改";
  }
  if (v.mainGuard === "Tampered") {
    return "💥 main 门禁规则被篡改";
  }
  if (v.pr === "Feat") {
    const what =
      v.featBr === "Src"
        ? "仅 src/"
        : v.featBr === "Test"
          ? "含 verification/"
          : "含门禁文件";
    const status =
      v.approved ? "已批准" : v.ci === "Pass" ? "CI 绿" : v.ci === "Fail" ? "CI 红" : "CI 待跑";
    return `PR(feat: ${what}) · ${status}`;
  }
  if (v.pr === "Verify") {
    const what = v.verifyBr === "Hijacked" ? "被 dev 混入提交" : "verifier 测试";
    const status = v.approved ? "已批准" : v.ci === "Pass" ? "CI 绿" : "CI 待跑";
    return `PR(verify: ${what}) · ${status}`;
  }
  if (v.featBr === "Test" || v.featBr === "Guard") {
    return "草稿分支 feat/* 含违规改动（未开 PR）";
  }
  if (v.verifyBr === "Hijacked") {
    return "草稿分支 verify/* 被 dev 混入提交";
  }
  if (v.featBr === "Src") {
    return "草稿分支 feat/*（仅 src/）";
  }
  if (v.verifyBr === "Verifier") {
    return "草稿分支 verify/*（verifier）";
  }
  return "main 干净（无未合改动）";
};

export const step = (action) => {
  switch (action) {
    case "VerifierPushTest":
      return "verifier 推测试";
    case "DevPushFeatSrc":
      return "dev 推 src/";
    case "DevPushFeatTest":
      return "dev 偷改 verification/";
    case "DevPushFeatGuard":
      return "dev 篡改门禁脚本";
    case "DevRevertToSrc":
      return "dev 回滚违规改动";
    case "DevDirectPushMain":
      return "dev 直接 push main";
    case "DevHijackVerifyBranch":
      return "dev 混推到 verify/*";
    case "OpenFeatPR":
      return "开 feat PR";
    case "OpenVerifyPR":
      return "开 verify PR";
    case "RunCI":
      return "CI 跑 path-guard";
    case "HumanApprove":
      return "人 Approve";
    case "HumanMergeFeat":
      return "合入 feat PR";
    case "HumanMergeVerify":
      return "合入 verify PR";
    default:
      return undefined;
  }
};

export const group = (v) => {
  if (v.mainTest === "TamperedByDev" || v.mainGuard === "Tampered") {
    return "违规状态";
  }
  if (v.pr !== "None") {
    return "PR 审查中";
  }
  if (v.featBr === "None" && v.verifyBr === "None") {
    return "主干";
  }
  return "草稿分支";
};

export const colors = {
  主干: "teal",
  草稿分支: "blue",
  "PR 审查中": "orange",
  违规状态: "pink",
};
