export const title = "nat-mode 人机协作流程原型";

export const state = (v) => {
  switch (v.phase) {
    case "Prototyping":
      return "原型探索中";
    case "SpecDraft":
      return "编写规格（需求/架构/状态模型）";
    case "SpecReview":
      return "规格待你确认";
    case "VerifyFirst":
      return "验证先行：先写会失败的检查";
    case "Implementing":
      return "Dev 实现中";
    case "VerifyRun":
      return "运行验证";
    case "PRReview":
      return v.evidence === "Fresh"
        ? "PR 待你审核（证据有效）"
        : "PR 待你审核（证据已过期）";
    case "Merged":
      return "已合并";
    case "Rejected":
      return "已放弃";
    default:
      return v.phase;
  }
};

export const step = (action) => {
  switch (action) {
    case "HumanAdoptDirection":
      return "你确认原型方向";
    case "HumanDropPrototype":
      return "你放弃原型";
    case "LeadSubmitSpec":
      return "lead 提交需求/架构/状态模型";
    case "HumanRequestSpecChanges":
      return "你要求修改规格";
    case "HumanRejectSpec":
      return "你否决规格";
    case "HumanApproveSpec":
      return "你批准规格";
    case "VerifierWriteRedChecks":
      return "verifier 先写检查（确认失败）";
    case "DevSubmitForVerify":
      return "dev 提交实现（旧证据失效）";
    case "VerifierPass":
      return "verifier 验证通过，附证据";
    case "VerifierFail":
      return "verifier 验证失败，打回";
    case "DevPushToPR":
      return "dev 向已开 PR 推新提交（证据失效）";
    case "HumanRequestChanges":
      return "你要求修改";
    case "HumanMergePR":
      return "你审核通过并合并";
    case "Done":
      return "已结束";
    default:
      return undefined;
  }
};

export const group = (v) => {
  switch (v.phase) {
    case "Prototyping":
      return "原型";
    case "SpecDraft":
    case "SpecReview":
      return "规格";
    case "VerifyFirst":
    case "Implementing":
    case "VerifyRun":
      return "开发与验证";
    case "PRReview":
      return "人工审核";
    case "Merged":
      return "合并";
    case "Rejected":
      return "放弃";
    default:
      return undefined;
  }
};

export const colors = {
  原型: "teal",
  规格: "blue",
  开发与验证: "purple",
  人工审核: "orange",
  合并: "yellow",
  放弃: "tan",
};
