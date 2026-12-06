/**
 * Conservative location-to-timezone suggestions for the customer form.
 * This is intentionally a small allow-list: unknown locations are left blank
 * so the user must provide and verify an IANA timezone instead of receiving a guess.
 */
function normalizeLocation(value: string): string {
  return value
    .trim()
    .toLocaleLowerCase()
    .normalize('NFKC')
    .replace(/[\s·._-]+/g, '')
}

function countryMatches(country: string, aliases: string[]): boolean {
  const normalized = normalizeLocation(country)
  return aliases.some((alias) => {
    const normalizedAlias = normalizeLocation(alias)
    // Short country codes must match exactly (e.g. 'US' must not match 'Australia').
    return normalizedAlias.length <= 2
      ? normalized === normalizedAlias
      : normalized.includes(normalizedAlias)
  })
}

function cityMatches(city: string, aliases: string[]): boolean {
  const normalized = normalizeLocation(city)
  return aliases.some((alias) => normalized === normalizeLocation(alias))
}

/**
 * Returns a recommendation only for explicitly mapped city/country pairs.
 * It does not claim to be a complete geocoder or holiday/location database.
 */
export function suggestTimezoneByLocation(
  country: string,
  city: string,
  region = '',
): string | null {
  if (!country.trim() || !city.trim()) return null

  if (countryMatches(country, ['美国', 'United States', 'USA', 'US'])) {
    if (cityMatches(city, ['洛杉矶', 'Los Angeles'])) return 'America/Los_Angeles'
    if (cityMatches(city, ['旧金山', 'San Francisco'])) return 'America/Los_Angeles'
    if (cityMatches(city, ['圣迭戈', 'San Diego'])) return 'America/Los_Angeles'
    if (cityMatches(city, ['萨克拉门托', 'Sacramento'])) return 'America/Los_Angeles'
    if (cityMatches(city, ['拉斯维加斯', 'Las Vegas'])) return 'America/Los_Angeles'
    if (cityMatches(city, ['西雅图', 'Seattle'])) return 'America/Los_Angeles'
    if (cityMatches(city, ['纽约', 'New York', 'New York City'])) return 'America/New_York'
    if (cityMatches(city, ['波士顿', 'Boston'])) return 'America/New_York'
    if (cityMatches(city, ['迈阿密', 'Miami'])) return 'America/New_York'
    if (cityMatches(city, ['亚特兰大', 'Atlanta'])) return 'America/New_York'
    if (cityMatches(city, ['华盛顿', 'Washington DC', 'Washington, DC'])) return 'America/New_York'
    if (cityMatches(city, ['芝加哥', 'Chicago'])) return 'America/Chicago'
    if (cityMatches(city, ['达拉斯', 'Dallas'])) return 'America/Chicago'
    if (cityMatches(city, ['休斯敦', 'Houston'])) return 'America/Chicago'
    if (cityMatches(city, ['丹佛', 'Denver'])) return 'America/Denver'
    if (cityMatches(city, ['凤凰城', 'Phoenix'])) return 'America/Phoenix'
    if (cityMatches(city, ['檀香山', 'Honolulu'])) return 'Pacific/Honolulu'
    if (cityMatches(city, ['安克雷奇', 'Anchorage'])) return 'America/Anchorage'

    // Portland exists in multiple US timezones; require an explicit region.
    if (cityMatches(city, ['波特兰', 'Portland'])) {
      if (countryMatches(region, ['Oregon', '俄勒冈'])) return 'America/Los_Angeles'
      if (countryMatches(region, ['Maine', '缅因'])) return 'America/New_York'
    }
  }

  if (countryMatches(country, ['德国', 'Germany', 'Deutschland'])) {
    if (cityMatches(city, ['柏林', 'Berlin', '慕尼黑', 'Munich', '法兰克福', 'Frankfurt', '汉堡', 'Hamburg'])) {
      return 'Europe/Berlin'
    }
  }

  if (countryMatches(country, ['日本', 'Japan'])) {
    if (cityMatches(city, ['东京', 'Tokyo', '大阪', 'Osaka', '京都', 'Kyoto'])) return 'Asia/Tokyo'
  }

  if (countryMatches(country, ['英国', 'United Kingdom', 'UK', 'Great Britain'])) {
    if (cityMatches(city, ['伦敦', 'London', '曼彻斯特', 'Manchester', '伯明翰', 'Birmingham'])) {
      return 'Europe/London'
    }
  }

  if (countryMatches(country, ['法国', 'France'])) {
    if (cityMatches(city, ['巴黎', 'Paris', '里昂', 'Lyon', '马赛', 'Marseille'])) return 'Europe/Paris'
  }

  if (countryMatches(country, ['加拿大', 'Canada'])) {
    if (cityMatches(city, ['温哥华', 'Vancouver'])) return 'America/Vancouver'
    if (cityMatches(city, ['多伦多', 'Toronto', '蒙特利尔', 'Montreal', '渥太华', 'Ottawa'])) {
      return 'America/Toronto'
    }
    if (cityMatches(city, ['卡尔加里', 'Calgary'])) return 'America/Edmonton'
  }

  return null
}
