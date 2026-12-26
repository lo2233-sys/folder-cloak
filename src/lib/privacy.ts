import type { SupportedLocale } from "../i18n/translations";
import type {
  DetectedEntityItem,
  EntityLocation,
  PrivacyEntityType,
  TableColumnProfile,
} from "../types/engine";

export const PRIVACY_TYPES: PrivacyEntityType[] = [
  "person",
  "phone",
  "id_number",
  "bank_card",
  "email",
  "org",
  "address",
  "other",
];

const labels: Record<SupportedLocale, string[]> = {
  "zh-CN": [
    "姓名",
    "电话",
    "证件号",
    "银行卡",
    "邮箱",
    "公司和机构",
    "地址",
    "其他（站点、项目）",
  ],
  en: [
    "Names",
    "Phones",
    "IDs",
    "Bank cards",
    "Email",
    "Organizations",
    "Addresses",
    "Sites and projects",
  ],
  ja: [
    "氏名",
    "電話番号",
    "証明書番号",
    "銀行カード",
    "メール",
    "組織",
    "住所",
    "施設・プロジェクト",
  ],
  ko: [
    "이름",
    "전화번호",
    "신분증",
    "은행 카드",
    "이메일",
    "기관",
    "주소",
    "시설 및 프로젝트",
  ],
  es: [
    "Nombres",
    "Teléfonos",
    "Documentos",
    "Tarjetas",
    "Correo",
    "Organizaciones",
    "Direcciones",
    "Sitios y proyectos",
  ],
  fr: [
    "Noms",
    "Téléphones",
    "Identifiants",
    "Cartes",
    "E-mail",
    "Organismes",
    "Adresses",
    "Sites et projets",
  ],
};

export function typeLabel(type: PrivacyEntityType, locale: SupportedLocale) {
  return labels[locale][PRIVACY_TYPES.indexOf(type)];
}

export function makeEntityKey(ent: DetectedEntityItem) {
  return JSON.stringify([ent.entity_type, ent.value]);
}

export function makeColumnKey(col: TableColumnProfile) {
  return JSON.stringify([
    col.path,
    col.sheet,
    col.col_index,
    col.row_start ?? 2,
  ]);
}

export function needsReview(ent: DetectedEntityItem) {
  return (
    ent.manual_index === undefined &&
    (ent.review_only || ent.entity_type === "other")
  );
}

export function sourceLabel(loc: EntityLocation, zh: boolean) {
  const sources = {
    name: zh ? "文件名" : "File name",
    directory: zh ? "文件夹名" : "Folder name",
    root: zh ? "根目录名" : "Root name",
    text: "",
    pdf: "",
    excel: "",
    ocr: zh ? "图片识别" : "OCR",
    field: zh ? "表单" : "Form",
    annotation: zh ? "批注" : "Annotation",
    bookmark: zh ? "书签" : "Bookmark",
    link: zh ? "链接" : "Link",
    attachment: zh ? "附件信息" : "Attachment",
  };
  return [
    loc.path === "." ? "" : loc.path,
    loc.sheet,
    loc.cell,
    loc.page && (zh ? `第 ${loc.page} 页` : `p. ${loc.page}`),
    loc.source && sources[loc.source],
  ]
    .filter(Boolean)
    .join(" · ");
}

export function isExcluded(path: string, excluded: Set<string>): boolean {
  for (const item of excluded) {
    if (path === item || path.startsWith(item + "/")) return true;
  }
  return false;
}
