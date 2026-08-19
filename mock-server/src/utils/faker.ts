/**
 * 内置假数据生成器
 * 提供中文姓名、手机号、公司名等常用业务数据的随机生成
 */

const SURNAMES = ['张', '王', '李', '赵', '刘', '陈', '杨', '黄', '周', '吴', '徐', '孙', '马', '朱', '胡', '郭', '林', '何', '高', '罗'];
const GIVEN_NAMES = ['伟', '芳', '秀英', '敏', '静', '强', '磊', '洋', '勇', '军', '杰', '娟', '艳', '涛', '明', '超', '丽', '霞', '平', '刚'];

const COMPANY_PREFIXES = ['杭州', '上海', '北京', '深圳', '广州', '南京', '成都', '武汉', '西安', '苏州'];
const COMPANY_NAMES = ['星辰', '云帆', '博远', '创智', '华信', '鼎盛', '天宏', '恒达', '瑞丰', '远景', '中软', '联想', '汇智', '盛景', '启航'];
const COMPANY_SUFFIXES = ['科技有限公司', '信息技术有限公司', '数据科技有限公司', '智能科技有限公司', '网络科技有限公司', '软件有限公司'];

const INDUSTRIES = ['互联网', '金融', '教育', '医疗', '制造业', '零售', '物流', '房地产', '能源', '农业'];
const CITIES = ['北京', '上海', '广州', '深圳', '杭州', '南京', '成都', '武汉', '西安', '重庆', '苏州', '天津'];
const PROVINCES = ['浙江', '江苏', '广东', '山东', '四川', '湖北', '湖南', '福建', '河南', '河北'];

function pick<T>(arr: T[]): T {
  return arr[Math.floor(Math.random() * arr.length)];
}

function randInt(min: number, max: number): number {
  return Math.floor(Math.random() * (max - min + 1)) + min;
}

function uuid(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function phoneNumber(): string {
  const prefixes = ['130', '131', '132', '133', '135', '136', '137', '138', '139', '150', '151', '152', '153', '155', '156', '157', '158', '159', '170', '171', '176', '177', '178', '180', '181', '182', '183', '184', '185', '186', '187', '188', '189'];
  return pick(prefixes) + String(randInt(10000000, 99999999));
}

function chineseName(): string {
  return pick(SURNAMES) + pick(GIVEN_NAMES);
}

function companyName(): string {
  return pick(COMPANY_PREFIXES) + pick(COMPANY_NAMES) + pick(COMPANY_SUFFIXES);
}

function email(): string {
  const domains = ['example.com', 'test.com', 'demo.cn', 'mock.com', 'sample.org'];
  const user = 'user' + randInt(100, 9999);
  return user + '@' + pick(domains);
}

function idCard(): string {
  const area = String(randInt(11, 65)) + String(randInt(1, 20)).padStart(2, '0') + String(randInt(1, 15)).padStart(2, '0');
  const year = randInt(1970, 2000);
  const month = String(randInt(1, 12)).padStart(2, '0');
  const day = String(randInt(1, 28)).padStart(2, '0');
  const seq = String(randInt(100, 999));
  return area + year + month + day + seq + 'X';
}

function address(): string {
  return pick(PROVINCES) + '省' + pick(CITIES) + '市某某路' + randInt(1, 999) + '号';
}

function datetime(offsetDays = 0): string {
  const now = new Date();
  now.setDate(now.getDate() + offsetDays);
  return now.toISOString();
}

function randomDatetimeInRange(daysAgo: number): string {
  const d = new Date();
  d.setDate(d.getDate() - randInt(0, daysAgo));
  d.setHours(randInt(0, 23), randInt(0, 59), randInt(0, 59));
  return d.toISOString();
}

// 自增计数器（按 key 隔离）
const counters: Record<string, number> = {};
function increment(key = 'default'): number {
  if (!counters[key]) counters[key] = 0;
  return ++counters[key];
}

/** 重置所有计数器（场景切换时调用） */
export function resetCounters(): void {
  for (const key of Object.keys(counters)) {
    delete counters[key];
  }
}

export const faker = {
  chineseName,
  phoneNumber,
  companyName,
  email,
  idCard,
  address,
  uuid,
  datetime,
  randomDatetimeInRange,
  increment,
  pick,
  randInt,
  industries: INDUSTRIES,
  cities: CITIES,
};
